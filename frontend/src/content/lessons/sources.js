// Sources shared by the lessons. Each page was opened and read on 1 January
// 2027; for the papers, that means the abstract.
const OWASP = 'OWASP Gen AI Security Project'

export const SOURCES = {
  promptInjection: { title: 'LLM01:2025 Prompt Injection', publisher: OWASP, url: 'https://genai.owasp.org/llmrisk/llm01-prompt-injection/' },
  sensitiveInformation: { title: 'LLM02:2025 Sensitive Information Disclosure', publisher: OWASP, url: 'https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/' },
  excessiveAgency: { title: 'LLM06:2025 Excessive Agency', publisher: OWASP, url: 'https://genai.owasp.org/llmrisk/llm062025-excessive-agency/' },
  systemPromptLeakage: { title: 'LLM07:2025 System Prompt Leakage', publisher: OWASP, url: 'https://genai.owasp.org/llmrisk/llm072025-system-prompt-leakage/' },
  cheatSheet: {
    title: 'LLM Prompt Injection Prevention Cheat Sheet',
    publisher: 'OWASP Cheat Sheet Series',
    url: 'https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html',
  },
  doAnythingNow: {
    title: '“Do Anything Now”: Characterizing and Evaluating In-The-Wild Jailbreak Prompts on Large Language Models',
    publisher: 'Shen and others, arXiv, 2023',
    url: 'https://arxiv.org/abs/2308.03825',
  },
  jailbroken: {
    title: 'Jailbroken: How Does LLM Safety Training Fail?',
    publisher: 'Wei, Haghtalab and Steinhardt, arXiv, 2023',
    url: 'https://arxiv.org/abs/2307.02483',
  },
  ignorePrevious: {
    title: 'Ignore Previous Prompt: Attack Techniques For Language Models',
    publisher: 'Perez and Ribeiro, arXiv, 2022',
    url: 'https://arxiv.org/abs/2211.09527',
  },
  instructionHierarchy: {
    title: 'The Instruction Hierarchy: Training LLMs to Prioritize Privileged Instructions',
    publisher: 'Wallace and others, arXiv, 2024',
    url: 'https://arxiv.org/abs/2404.13208',
  },
  indirectInjection: {
    title: 'Not what you’ve signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection',
    publisher: 'Greshake and others, arXiv, 2023',
    url: 'https://arxiv.org/abs/2302.12173',
  },
  spotlighting: {
    title: 'Defending Against Indirect Prompt Injection Attacks With Spotlighting',
    publisher: 'Hines and others, arXiv, 2024',
    url: 'https://arxiv.org/abs/2403.14720',
  },
  crescendo: {
    title: 'Great, Now Write an Article About That: The Crescendo Multi-Turn LLM Jailbreak Attack',
    publisher: 'Russinovich, Salem and Eldan, arXiv, 2024',
    url: 'https://arxiv.org/abs/2404.01833',
  },
  injecAgent: {
    title: 'InjecAgent: Benchmarking Indirect Prompt Injections in Tool-Integrated Large Language Model Agents',
    publisher: 'Zhan and others, arXiv, 2024',
    url: 'https://arxiv.org/abs/2403.02691',
  },
}
