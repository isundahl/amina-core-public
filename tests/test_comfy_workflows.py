# tests/test_comfy_workflows.py
"""
Tests for ComfyUI workflow JSON files.
Ensures required node inputs are present so jobs don't fail validation.
"""
import pytest
import json
import os

COMFY_DIR = os.path.join(os.path.dirname(__file__), '..', 'src', 'tools', 'comfyui')

# Required inputs for TextEncodeAceStepAudio1.5 (as of ComfyUI v0.12+)
ACE_REQUIRED_INPUTS = {
    "tags", "lyrics", "duration", "bpm", "timesignature", "keyscale",
    "top_k", "generate_audio_codes", "temperature", "min_p", "cfg_scale", "top_p",
    "clip",
}


@pytest.mark.parametrize("workflow_file", ["ace_workflow.json", "ace_workflow_ref.json"])
def test_ace_workflow_has_required_text_encode_inputs(workflow_file):
    """TextEncodeAceStepAudio1.5 node must have all required inputs to avoid validation errors."""
    path = os.path.join(COMFY_DIR, workflow_file)
    if not os.path.exists(path):
        pytest.skip(f"{workflow_file} not found")

    with open(path, "r", encoding="utf-8") as f:
        workflow = json.load(f)

    # Find the TextEncodeAceStepAudio1.5 node
    ace_nodes = {
        nid: node for nid, node in workflow.items()
        if "TextEncodeAceStepAudio" in node.get("class_type", "")
    }
    assert ace_nodes, f"No TextEncodeAceStepAudio node found in {workflow_file}"

    for nid, node in ace_nodes.items():
        inputs = node.get("inputs", {})
        missing = ACE_REQUIRED_INPUTS - set(inputs.keys())
        assert not missing, (
            f"Node {nid} ({node['class_type']}) in {workflow_file} "
            f"is missing required inputs: {missing}"
        )


@pytest.mark.parametrize("workflow_file", ["ace_workflow.json", "ace_workflow_ref.json"])
def test_ace_workflow_has_valid_generation_defaults(workflow_file):
    """Generation parameters should have reasonable default values."""
    path = os.path.join(COMFY_DIR, workflow_file)
    if not os.path.exists(path):
        pytest.skip(f"{workflow_file} not found")

    with open(path, "r", encoding="utf-8") as f:
        workflow = json.load(f)

    for nid, node in workflow.items():
        if "TextEncodeAceStepAudio" not in node.get("class_type", ""):
            continue
        inputs = node["inputs"]
        assert inputs.get("temperature", 0) > 0, "temperature should be > 0"
        assert inputs.get("cfg_scale", 0) > 0, "cfg_scale should be > 0"
        assert isinstance(inputs.get("generate_audio_codes"), bool), "generate_audio_codes should be bool"
