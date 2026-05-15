"""Fine-tune Gemma 4 31B for Amina using Unsloth QLoRA.

Prerequisites:
    pip install unsloth peft bitsandbytes trl
    (Or install Unsloth Studio which handles all deps)

Usage:
    1. Generate dataset first:
       python scripts/generate_finetune_data.py -o data/amina_finetune_dataset.json

    2. Run training:
       python scripts/train_amina_gemma4.py

    3. Export to GGUF:
       python scripts/train_amina_gemma4.py --export-only

Config notes (from Ian's NOTES.md):
    - Using NON-THINKING variant (standard gemma-4 template, no <|think|>)
    - QLoRA: 4-bit base model, LoRA adapters on attention + MLP
    - RTX 5090 (32GB VRAM) — should fit 31B in 4-bit with gradient checkpointing
    - Target loss: 1-3 is normal baseline for 31B
    - If loss inflates to 100+, update Unsloth (gradient accumulation bug)
"""

import argparse
import json
import os
import sys

# Configurable parameters
MODEL_NAME = "unsloth/gemma-4-31B-it"  # or local path
DATASET_PATH = "data/amina_finetune_dataset.json"
OUTPUT_DIR = "models/amina-gemma4-finetune"
GGUF_OUTPUT = "models/amina-gemma4-31B-finetune"
MAX_SEQ_LENGTH = 2048      # Halved to save activation memory
BATCH_SIZE = 1             # Reduced to minimum
GRADIENT_ACCUMULATION = 8  # Doubled to maintain your effective batch of 8
LORA_RANK = 16
LORA_ALPHA = 32
LORA_DROPOUT = 0.05
LEARNING_RATE = 2e-4
MAX_STEPS = 120  # Adjust based on dataset size
WARMUP_STEPS = 10
QUANT_METHOD = "q5_k_m"  # q4_k_m, q5_k_m, q8_0, UD-Q4_K_XL


def check_dependencies():
    """Verify all required packages are installed."""
    missing = []
    for pkg in ["unsloth", "peft", "bitsandbytes", "trl", "datasets"]:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)

    if missing:
        print(f"Missing packages: {', '.join(missing)}")
        print(f"Install with: pip install {' '.join(missing)}")
        print("Or install Unsloth Studio for RTX 50-series support.")
        return False
    return True


def load_and_prepare_model():
    """Load Gemma 4 31B with 4-bit quantization and add LoRA adapters."""
    from unsloth import FastLanguageModel
    import torch

    print(f"Loading model: {MODEL_NAME}")
    print(f"Max sequence length: {MAX_SEQ_LENGTH}")
    print(f"4-bit quantization: enabled")

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=MODEL_NAME,
        max_seq_length=MAX_SEQ_LENGTH,
        dtype=None,  # Auto-detect (bf16 for Ampere+)
        load_in_4bit=True,
    )

    print(f"Adding LoRA adapters (rank={LORA_RANK}, alpha={LORA_ALPHA})")
    model = FastLanguageModel.get_peft_model(
        model,
        r=LORA_RANK,
        target_modules=[
            "q_proj", "k_proj", "v_proj", "o_proj",
            "gate_proj", "up_proj", "down_proj",
        ],
        lora_alpha=LORA_ALPHA,
        lora_dropout=LORA_DROPOUT,
        bias="none",
        use_gradient_checkpointing=True,
        random_state=3407,
    )

    return model, tokenizer


def load_dataset_sharegpt():
    """Load the Amina training dataset in ShareGPT format."""
    from datasets import load_dataset

    if not os.path.exists(DATASET_PATH):
        print(f"Dataset not found: {DATASET_PATH}")
        print("Generate it first: python scripts/generate_finetune_data.py")
        sys.exit(1)

    print(f"Loading dataset from: {DATASET_PATH}")
    dataset = load_dataset("json", data_files=DATASET_PATH, split="train")
    print(f"Loaded {len(dataset)} conversations")
    return dataset


def format_dataset(dataset, tokenizer):
    from unsloth.chat_templates import standardize_sharegpt, get_chat_template

    # Standardize to Unsloth format
    dataset = standardize_sharegpt(dataset)

    # Apply the Gemma 4 template
    tokenizer = get_chat_template(
        tokenizer,
        chat_template="gemma-4", 
    )

    def apply_template(examples):
        texts = []
        for convo in examples["conversations"]:
            cleaned_convo = []
            
            for msg in convo:
                role = msg["role"]
                content = msg["content"]

                # Gemma strictly rejects 'system' roles; fold them into 'user'
                if role == "system":
                    role = "user"

                # Merge consecutive messages from the same role to maintain alternation
                if cleaned_convo and cleaned_convo[-1]["role"] == role:
                    cleaned_convo[-1]["content"] += "\n\n" + content
                else:
                    cleaned_convo.append({"role": role, "content": content})

            text = tokenizer.apply_chat_template(
                cleaned_convo,
                tokenize=False,
                add_generation_prompt=False,
            )
            texts.append(text)
            
        return {"text": texts}

    dataset = dataset.map(apply_template, batched=True)
    return dataset, tokenizer


def train(model, tokenizer, dataset):
    """Run the QLoRA fine-tuning loop."""
    from trl import SFTTrainer
    from transformers import TrainingArguments
    import torch

    print(f"\nTraining configuration:")
    print(f"  Batch size: {BATCH_SIZE}")
    print(f"  Gradient accumulation: {GRADIENT_ACCUMULATION}")
    print(f"  Effective batch: {BATCH_SIZE * GRADIENT_ACCUMULATION}")
    print(f"  Learning rate: {LEARNING_RATE}")
    print(f"  Max steps: {MAX_STEPS}")
    print(f"  Warmup steps: {WARMUP_STEPS}")

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=dataset,
        dataset_text_field="text",
        max_seq_length=MAX_SEQ_LENGTH,
        args=TrainingArguments(
            per_device_train_batch_size=BATCH_SIZE,
            gradient_accumulation_steps=GRADIENT_ACCUMULATION,
            warmup_steps=WARMUP_STEPS,
            max_steps=MAX_STEPS,
            learning_rate=LEARNING_RATE,
            fp16=not torch.cuda.is_bf16_supported(),
            bf16=torch.cuda.is_bf16_supported(),
            logging_steps=1,
            optim="adamw_8bit",
            weight_decay=0.01,
            lr_scheduler_type="linear",
            seed=3407,
            output_dir=OUTPUT_DIR,
            save_strategy="steps",
            save_steps=30,
        ),
    )

    print("\nStarting training...")
    print("Watch the loss curve: 1-3 is normal for 31B.")
    print("If loss inflates to 100+, update Unsloth.\n")

    stats = trainer.train()

    print(f"\nTraining complete!")
    print(f"  Final loss: {stats.training_loss:.4f}")
    print(f"  Total steps: {stats.global_step}")

    return trainer


def export_gguf(model, tokenizer):
    """Export fine-tuned model to GGUF format for llama-cpp-python."""
    print(f"\nExporting to GGUF (quantization: {QUANT_METHOD})")
    print(f"Output: {GGUF_OUTPUT}")

    model.save_pretrained_gguf(
        GGUF_OUTPUT,
        tokenizer,
        quantization_method=QUANT_METHOD,
    )

    # Find the generated file
    for fname in os.listdir(GGUF_OUTPUT):
        if fname.endswith(".gguf"):
            full_path = os.path.join(GGUF_OUTPUT, fname)
            size_gb = os.path.getsize(full_path) / (1024 ** 3)
            print(f"\nGGUF file: {full_path}")
            print(f"Size: {size_gb:.1f} GB")
            print(f"\nTo use in Amina Core:")
            print(f"  1. Move the .gguf file to models/")
            print(f"  2. Select it from Settings > Brain Model dropdown")
            print(f"  3. Re-login to load the new model")
            break

    print("\nDone! Your fine-tuned Amina model is ready.")


def main():
    global DATASET_PATH, MAX_STEPS, QUANT_METHOD
    parser = argparse.ArgumentParser(description="Fine-tune Gemma 4 31B for Amina")
    parser.add_argument("--export-only", action="store_true",
                        help="Skip training, just export existing checkpoint to GGUF")
    parser.add_argument("--dataset", default=DATASET_PATH,
                        help=f"Training dataset path (default: {DATASET_PATH})")
    parser.add_argument("--steps", type=int, default=MAX_STEPS,
                        help=f"Max training steps (default: {MAX_STEPS})")
    parser.add_argument("--quant", default=QUANT_METHOD,
                        help=f"GGUF quantization method (default: {QUANT_METHOD})")
    args = parser.parse_args()

    DATASET_PATH = args.dataset
    MAX_STEPS = args.steps
    QUANT_METHOD = args.quant

    if not check_dependencies():
        sys.exit(1)

    if args.export_only:
        # Load from checkpoint and export
        from unsloth import FastLanguageModel
        print(f"Loading checkpoint from {OUTPUT_DIR}...")
        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name=OUTPUT_DIR,
            max_seq_length=MAX_SEQ_LENGTH,
            dtype=None,
            load_in_4bit=True,
        )
        export_gguf(model, tokenizer)
    else:
        # Full pipeline
        model, tokenizer = load_and_prepare_model()
        dataset = load_dataset_sharegpt()
        dataset, tokenizer = format_dataset(dataset, tokenizer)
        trainer = train(model, tokenizer, dataset)
        export_gguf(model, tokenizer)


if __name__ == "__main__":
    main()
