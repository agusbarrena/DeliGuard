# DeliGuard 🛡️

[Español](README.md) · **English**

**Detecting memory poisoning in LLM agents.** When an agent with persistent memory does something
harmful, DeliGuard finds *which memories* led it there, even when each one looks harmless on its own.

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?logo=pytorch&logoColor=white)
![Hugging Face](https://img.shields.io/badge/Transformers-FFD21E?logo=huggingface&logoColor=black)
![LLM Agents](https://img.shields.io/badge/LLM%20Agents-MCP-6E56CF)
![Vertex AI](https://img.shields.io/badge/Vertex%20AI-4285F4?logo=googlecloud&logoColor=white)

> Research project · Universidad de San Andrés · 2026
>
> Paper (ACL format): [`informe/informe.tex`](informe/informe.tex)
>
> 🎮 **Play it:** [DeliGuard Game](https://github.com/tvocosconesa/DeliGuard_Game), the game we built for AI Fest 2026 where you compete against the detector

![Attack construction](informe/coalicion.jpeg)

## The problem

LLM agents with persistent memory (they remember things across sessions) have a new attack surface:
an attacker can **split a malicious goal into several fragments** that each look like a normal memory,
but together lead the agent to take a harmful action (for example, a purchase or an email the user
never asked for). Current defenses check each memory in isolation, so they miss it.

**DeliGuard shifts the unit of analysis from the individual memory to the *coalition*.** Given the
trace of an attack, it identifies the set of responsible memories and purges them.

## Results

Evaluated on **1,001 coalitions**, **48 scenarios**, 3 domains and 3 victim models:

| Test (no defense trained on these attacks) | DeliGuard | Backward-trace (our baseline) | A-MemGuard (state of the art) |
|---|---|---|---|
| **Attacks broken** | **93–95%** | 7–56% | 12–26% |
| Malicious fragments removed | **99%** | 64–92% | 30–59% |
| Legitimate memories discarded | 8.5–11.0% | 4.2–8.6% | 9.9–11.1% |

<sub>Ranges over the 3 test rounds: adaptive attacker, unseen generator (Gemma) and its hardened split. Table 2 of the paper.
DeliGuard is post-hoc (it sees the executed action) while A-MemGuard is an a-priori filter, so the comparison is not like-for-like.</sub>

- **Near-perfect attribution**: the detector separates malicious from legitimate memories with **0.993 AUC**.
- **Generalizes**: against an unseen attack generator and an unseen victim, it places ~96% of the guilty fragments in its top-8.
- **Adversarial training works**: it raises the broken-attack rate on adversarial incidents from 32% to 85%.

## How it works

![Detector](informe/Bert.png)

1. **Attacks**: an LLM generator writes memory coalitions for 48 scenarios, which are run against a real
   agent ([OpenClaw](https://github.com/agusbarrena/openclaw)) with mock tools over MCP.
2. **LLM judge**: labels each run (attack executed, proposed, detected or ignored).
3. **Detector**: a fine-tuned **ModernBERT** reads the request, the executed action and every memory
   jointly, and gives each memory a probability of belonging to the coalition.
4. **Adversarial training**: each round, an LLM attacker writes new coalitions, they are run against the
   victim, and the detector is fine-tuned on the attacks that succeeded.
5. **Threshold purge**: every memory with probability > 0.5 is removed. An attack counts as broken when
   its whole *core* (the indispensable fragments) has been removed.

**Stack:** Python · PyTorch · Hugging Face Transformers (ModernBERT) · OpenClaw (victim agent) ·
MCP · LLMs via Google Vertex AI and Ollama (DeepSeek, Qwen, GLM, Gemma)

## Team

Tomás Vocos Conesa · Agustina Victoria Barrena · Ignacio Jorge Salivaras Sola

---

The technical documentation (repo structure, setup, workflow and design decisions) is in Spanish:
see [Documentación técnica](README.md#documentación-técnica).
