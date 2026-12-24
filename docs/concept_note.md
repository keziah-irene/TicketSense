# TicketSense: Concept Note

> Draft. Model choice and caching results will be confirmed with measurements from Milestones 4 and 5.

## 1. Why prompting rather than fine-tuning or RAG?

The knowledge TicketSense needs is small and stable: five categories, a few priority levels and one short IT policy file. All of it fits in a single prompt, so the model can see the full policy on every call.

- **Fine-tuning** needs a large labelled dataset, costs time and money, and must be redone every time the policy or categories change. It also makes answers harder to trace back to a source.
- **RAG** adds an embedding step, a vector database and retrieval tuning. With one short document, retrieval brings no benefit and adds a new failure mode: retrieving the wrong chunk.
- **Prompting** is cheap, quick to change (versioned prompt files) and easy to test against the eval sets.

**When RAG becomes the better choice:** when the knowledge base grows beyond what fits comfortably in the context window, for example many policies, manuals and past tickets across departments, or when documents change often and only a few passages are relevant to each question.

## 2. Model choice

A Claude model called through OpenRouter, set through `LLM_MODEL` in settings so it can be changed without a code change. OpenRouter gives one key and one OpenAI-compatible API for every model, which makes it easy to compare models on the same eval set.

- **Chosen: `anthropic/claude-haiku-5.5`.** Triage is short classification with a fixed schema, which suits a fast, low-cost model. Measured with triage_v1: 10/10 on category and priority, 12/12 on needs_human, about 1,250 input and 200 output tokens per call, about 1.5 s per call.
- At the prices in settings, one triage call is estimated at about $0.0002, so the whole 12-ticket evaluation of both prompts cost about one cent.
- **Fallback: a mid-tier model (Sonnet class)** only if accuracy drops on new tickets. The checkpoint is met, so the extra cost is not justified now.

## 3. Hallucination, knowledge cutoff and context window in /ask

- **Hallucination:** the model may invent a plausible-sounding rule. Mitigations: answer only from the policy text, name the section used, say clearly when the policy does not cover the question, and check this with `ask_eval.csv`, which includes out-of-scope questions.
- **Knowledge cutoff:** mostly irrelevant, because answers must come from the policy in the prompt, not from training data. The risk is the model mixing in general or outdated IT knowledge, so the prompt forbids outside knowledge.
- **Context window:** the policy, the system prompt, the conversation history and the answer must all fit. History is limited to recent turns, and tokens are counted before each call. If the policy grew past a comfortable share of the window, that would be the signal to move to RAG.

## 4. Batch processing vs prompt caching

- **Batch processing:** triaging the whole backlog of clean tickets. It is not interactive and results can wait. A provider batch API (such as Anthropic's Message Batches) costs less per call; OpenRouter does not offer one, so in this project batch triage would be a script that loops over tickets with rate limiting.
- **Prompt caching:** `/ask`, where the same policy text is sent at the start of every request, and triage, where the system prompt and few-shot examples repeat on every call. Caching the fixed prefix lowers cost and latency on repeated calls. Through OpenRouter, Claude models take a `cache_control` marker on the policy text, and `usage.prompt_tokens_details.cached_tokens` shows whether caching took effect. A short prompt may fall below the minimum cacheable size, so "not cached" is a valid result.
