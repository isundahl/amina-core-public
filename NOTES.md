# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

I read your notes, the issue was that the profile memory noted the refusal and then amina kept repeating that. I don't think our context was formatted for GPT OSS properly, it didn't seem to understand the context before the query I asked. It gets really tripped up with the previous context, I think the issue is it has it's own internal memory caching unlike the other models and then we are repeating it with recent context, maybe we should disable the recent context for GPT OSS. Unless you have a better idea for why it's happening? Also, for the parameters, you changed a couple like the temperature and the repeat penalty, let's make that configurable and based on the model. I don't want the other models messed up because we tried to configure GPT OSS. GPT OSS uses that, but make our other models still use the base configuration. Make those parameters another configurable setting that's based on the model and can be changed for the respective model. (DONE — per-model params: _MODEL_PARAMS registry in server.py, get_model_params() function, AsyncLlamaCPP stores repeat_penalty, transition_to_active/swap_brain_model use model-specific params. GPT-OSS: temp=0.7, repeat_penalty=1.15. Other models: temp=1.0, repeat_penalty=1.05.)

Let's work on improving the memory system now, the semantic search was interesting. Are you sure the profile memory is correct? I keep having issues with it. I suppose that's because gpt oss is having trouble speaking coherently, but the background task should be extracting personal facts to never forget in the profile. A question I asked is not a profile detail. Here is an example of what it just recorded:

Ian
Ian wants to know recurring interests, work patterns, relationships, habits, schedule tendencies.

The key, data pairing doesn't seem to ever work. She listed the "key" as Ian and then the data there is just going to mess the model up. The memories should be extra context. And in the specific case of the profile, it should be facts about the user. Maybe the issue is the model tries to come up with a fact even if there isn't one available. When there is a conversation it's analyzing, it needs to focus on extracting facts from either side of the conversation I think. And if there aren't any important ones, it can also just return nothing. (DONE — 4 fixes: (1) expanded _BAD_FACT_KEYS with user names + generic labels, (2) added validation rejecting user-name-as-key and request-like values like "Ian wants to know...", (3) rewrote extraction prompt to emphasize "NEVER use a person's name as a key" + "Questions are NOT facts" + "return {} if unsure", (4) same treatment for periodic synthesis prompt. RE: GPT-OSS context — the recent context issue may need further investigation; the repetition override + analysis pre-fill should help, but if the model still struggles with recent context, disabling it for harmony models is a valid next step.)