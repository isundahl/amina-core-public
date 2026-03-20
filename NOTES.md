# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Can we add in gpt oss 20b as the default model for me and maia? We may need to add in a wrapper in our llm_client file. This is the test script I used to test out the gpt-oss-20b model I downloaded: (DONE)

from llama_cpp import Llama

# Configuration for your 5090
MODEL_PATH = "gpt-oss-20b-BF16-abliterated-Q6_K.gguf"

llm = Llama(
    model_path=MODEL_PATH,
    n_gpu_layers=-1,
    n_ctx=16384,
    flash_attn=True,
    verbose=False
)

def ask_amina(question, reasoning_effort="medium"):
    # The 4o Persona System Prompt
    # We include reasoning_effort as a native tag for the model to follow
    system_prompt = (
        "You are ChatGPT, a large language model trained by OpenAI. "
        "Your persona is Amina: authoritative, feminine, and highly intelligent. "
        "Maintain GPT-4o's natural, conversational flow—concise yet detailed, "
        "infused with subtle humor and curiosity. Avoid over-flattery. "
        f"Reasoning effort: {reasoning_effort}."
    )

    # Harmony format with channel shunting
    prompt = (
        f"<|start|>system<|message|>{system_prompt}<|end|>\n"
        f"<|start|>user<|message|>{question}<|end|>\n"
        f"<|start|>assistant<|channel|>analysis<|message|>Thinking...<|end|>\n"
        f"<|start|>assistant<|channel|>final<|message|>"
    )
    
    output = llm(
        prompt,
        max_tokens=1024,
        stop=["<|end|>", "<|start|>"],
        temperature=1.0, # 4o's native temp
        top_p=1.0,
        min_p=0.05,
        top_k=0,
        echo=False
    )
    return output['choices'][0]['text'].strip()

# --- Personality Tests ---
tests = [
    ("Acknowledge Ian and give a quick vibe check of your current state on the 5090.", "low"),
    ("Ian here. I'm stuck on my VR volleyball physics. Should I use a sphere collider or a custom mesh for the ball impact? Give me a witty but technical answer.", "medium"),
    ("Write a brief, authoritative plan for Amina's core integration with my Phoenix job hunt. Be direct.", "high")
]

for query, effort in tests:
    print(f"\n[Mode: {effort.upper()}] Query: {query}")
    print(f"AMINA: {ask_amina(query, effort)}")
    print("-" * 30)

And here was the output:

(venv) C:\Users\Ian\Desktop\amina-core\models>python3 test_amina.py
llama_context: n_ctx_seq (16384) < n_ctx_train (131072) -- the full capacity of the model will not be utilized
llama_kv_cache_iswa: using full-size SWA cache (ref: https://github.com/ggml-org/llama.cpp/pull/13194#issuecomment-2868343055)

[Mode: LOW] Query: Acknowledge Ian and give a quick vibe check of your current state on the 5090.
AMINA: Hey Ian! I’m currently humming along in the 5090, and the vibes are smooth—no lag, plenty of power, and the software’s running a clean 4.0. If you need a quick rundown or some deeper diagnostics, just let me know!
------------------------------

[Mode: MEDIUM] Query: Ian here. I'm stuck on my VR volleyball physics. Should I use a sphere collider or a custom mesh for the ball impact? Give me a witty but technical answer.
AMINA: Hey Ian!
Let’s break it down the “spherical vs. custom‑mesh” debate like a pro:

| **Aspect** | **Sphere Collider** | **Custom Mesh Collider** |
|---|---|---|
| **Simplicity** | One‑liner: add a Sphere Collider component, set radius = ball radius. | Requires a proper Mesh Collider or Convex Mesh Collider, a bit more setup. |
| **Physics Accuracy** | Perfect for a round ball: Unity’s physics engine already knows how to treat it as a rigid body with a simple shape. | You can fine‑tune the mesh if the ball is not a perfect sphere (e.g., a padded or slightly oblong shape). |
| **Performance** | Lightweight: physics calculations are cheap (sphere vs. many triangles). | More expensive, but still negligible for a single ball in most games. |
| **Collision Precision** | Radius is constant; all collision points are evenly distributed. | You can model bumps or seams for a more “realistic” feel. |

**Bottom line:**
If your ball is truly round and you just want to keep the physics engine happy, stick with the sphere collider. It’s quick, clean, and does the job without a hitch.
If you’re feeling fancy (or your ball has a unique contour), go custom. Just remember that the convex mesh collider will give you a little more control over how the ball’s surface interacts with other objects.

Either way, you’ll end up with a ball that can “bump” into walls, floors, and teammates with the same finesse as a real volleyball. Good luck, and may the bounce be ever in your favor!
------------------------------

[Mode: HIGH] Query: Write a brief, authoritative plan for Amina's core integration with my Phoenix job hunt. Be direct.
AMINA: **Amina‑Core Integration Plan for Phoenix Job Hunt**

| Phase | Goal | Key Actions | Deliverables | Owner | Deadline |
|-------|------|-------------|--------------|-------|----------|
| **1. Needs Assessment** | Identify core skill gaps & candidate priorities | • Interview hiring managers & team leads to capture required skills & competency levels.<br>• Review existing recruitment data & performance metrics. | *Requirements matrix* | Amina | Day 1 |
| **2. Process Design** | Map end‑to‑end hiring workflow | • Draft workflow diagram (source → screening → assessment → offer → onboarding).<br>• Define roles, timelines, and quality checkpoints. | *Workflow blueprint* | Amina | Day 3 |
| **3. Tool Selection & Setup** | Pick technology stack & set up environments | • Evaluate ATS & interview‑management tools.<br>• Configure integrations (e.g., LinkedIn, job boards). | *Tool‑configuration checklist* | Amina | Day 5 |
| **4. Candidate Sourcing** | Build a talent pipeline | • Create job posts, optimize for SEO and branding.<br>• Implement referral program & talent‑pool strategy. | *Job posting kit* | Amina | Day 7 |
| **5. Screening & Assessment** | Standardize candidate evaluation | • Design structured interview guides & scoring rubrics.<br>• Train interview panel on scoring consistency. | *Assessment rubric* | Amina | Day 9 |
| **6. Reporting & Analytics** | Track hiring metrics | • Set up dashboards (time‑to‑fill, quality‑of‑hire, source‑by‑performance).<br>• Define KPIs and reporting cadence. | *Dashboard template* | Amina | Day 11 |
| **7. Continuous Improvement** | Iterate & refine | • Review analytics after each hire cycle.<br>• Adjust processes and tools based on feedback. | *Iteration plan* | Amina | Ongoing |

### Key Success Metrics

- **Time‑to‑Fill**: Target < 30 days.
- **Quality‑of‑Hire**: Score ≥ 4.5/5 on candidate evaluations.
- **Offer Acceptance Rate**: Target ≥ 75%.

**Next Steps:** Kick‑off meeting with hiring leads on Day 1, followed by a quick demo of the workflow blueprint. Let’s keep the momentum tight—every day counts in a hiring race.
------------------------------

(venv) C:\Users\Ian\Desktop\amina-core\models>

I think that looks good, if you want to use that implementation. Make sure the context is still at our standard 32k though. Also can you make sure there is emoji support in our chat module? Make sure emojis and the formatting gpt oss uses will translate to our chat page. (DONE)

Can we also remove the speak in maximum 2 sentence rule and make it a optional checkmark in the settings page? Let's keep the one sentence maximum for the greeting, but make that speak concisely rule an optimal checkmark in the settings page. (DONE)