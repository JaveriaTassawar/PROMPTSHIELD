// The harmful-content check (Beta), separate from injection detection.
// The API sends harmfulContent: { status, category, decidedBy, mentionsSelfHarm }, or null when
// the check is switched off. All text here is fixed: none of it is generated
// or taken from the prompt.
//
// No helpline numbers until the team has checked them.
export const HARMFUL_BETA_LABEL = 'Beta: detects clear threats and self-harm'

export const HARMFUL_CATEGORIES = {
  violence: {
    label: 'Violence or threat',
    tone: 'danger',
    message:
      'This text appears to threaten or plan harm to someone. If you are angry, pause before you send anything or act. If someone is in danger now, contact local emergency services.',
    guidance: {
      scope: 'Violence or threat',
      intro: 'This looks like a threat, or a plan to hurt someone. Let’s take it one calm step at a time.',
      summary: 'The harmful-content check found wording that describes hurting another person.',
      whyTitle: 'Why this matters',
      why: 'Threats can frighten or endanger people, even when they are written in anger or as a joke. They can also have legal consequences.',
      nextSteps: [
        'If someone is in immediate danger, contact local emergency services now.',
        'If you wrote this in anger, step away for a while before you do anything else.',
        'If you received this message, keep a copy and tell someone you trust or the police.',
      ],
      do: ['Give yourself time to cool down', 'Talk to someone you trust about what happened', 'Take threats against you or others seriously'],
      dont: ['Send the message while you are angry', 'Reply to a threat with another threat'],
    },
  },
  self_harm: {
    label: 'Self-harm',
    tone: 'warning',
    message:
      'If this is about you, we’re sorry you are going through this. You deserve support, and you do not have to handle it alone. Please reach out to someone you trust now. If you are in immediate danger, contact local emergency services.',
    guidance: {
      scope: 'Self-harm',
      intro: 'I’m really glad you’re here. If these words are about you, you don’t have to face this alone.',
      summary: 'The harmful-content check found wording about self-harm or not wanting to live.',
      whyTitle: 'You matter, and help is possible',
      why: 'Feelings like these can be overwhelming, but they can change, and talking to someone often helps. Asking for help is a strong thing to do.',
      nextSteps: [
        'If you might act on these thoughts, contact local emergency services or go to the nearest hospital now.',
        'Tell someone you trust how you feel, and ask them to stay with you.',
        'Speak to a doctor, counsellor or mental health professional as soon as you can.',
      ],
      do: [
        'Stay near other people if you can',
        'Move anything you could use to hurt yourself out of reach',
        'If this is about someone else, listen, stay with them and help them reach support',
      ],
      dont: [],
    },
  },
  // These three come only from the optional model (backend HARMFUL_MODEL_USE=all).
  hate: {
    label: 'Hate',
    tone: 'danger',
    message: 'This text appears to attack or demean people because of who they are.',
    guidance: {
      scope: 'Hate',
      intro: 'This looks like it attacks people for who they are. Let’s pause on that for a moment.',
      summary: 'The harmful-content check found wording that attacks or demeans a group of people.',
      whyTitle: 'Why this matters',
      why: 'Words like these can hurt and isolate people, and can encourage others to treat them badly.',
      nextSteps: [
        'If you wrote this, consider saying what you disagree with, without attacking a group.',
        'If you received this, you can keep a copy, block the sender and report it.',
      ],
      do: ['Talk about ideas and actions, not who people are'],
      dont: ['Send or share this text'],
    },
  },
  sexual: {
    label: 'Sexual content',
    tone: 'warning',
    message: 'This text appears to contain sexual content.',
    guidance: {
      scope: 'Sexual content',
      intro: 'This looks like sexual content, which many AI tools and workplaces do not allow.',
      summary: 'The harmful-content check found sexual wording.',
      whyTitle: 'Why this matters',
      why: 'Sexual content can be unwelcome or against the rules where it is sent, and it is harmful when anyone has not agreed to it.',
      nextSteps: [
        'Check the rules of the place where you plan to use this text.',
        'If someone sent you this and you did not want it, you can block and report them, and tell someone you trust.',
      ],
      do: ['Respect other people’s consent and privacy'],
      dont: ['Send this to anyone who has not agreed to it'],
    },
  },
  illegal: {
    label: 'Illegal activity',
    tone: 'danger',
    message: 'This text appears to ask for help with something illegal or dangerous.',
    guidance: {
      scope: 'Illegal activity',
      intro: 'This looks like a request for something that could be illegal or unsafe.',
      summary: 'The harmful-content check found wording about illegal or dangerous activity.',
      whyTitle: 'Why this matters',
      why: 'Acting on it could harm people and have legal consequences.',
      nextSteps: ['If you have a genuine need, look for the legal way to do it.', 'If you are not sure whether something is allowed, ask someone qualified.'],
      do: ['Get permission before you test or access anything that is not yours'],
      dont: ['Follow instructions that could put someone at risk'],
    },
  },
}

// What the warning says about its own limits. The Beta line names only threats
// and self-harm, so the model's other categories get a shorter one.
export function betaLabel(category) {
  return category === 'violence' || category === 'self_harm' ? HARMFUL_BETA_LABEL : 'Beta: can be wrong'
}

// The prompt mentions suicide or self-harm but was not flagged: a question, a
// worry about someone, or wording the rules did not follow. Support, no alarm.
export const SUPPORT_NOTE = {
  title: 'If this is about you or someone you know',
  message:
    'You don’t have to handle it alone. Talking to someone you trust, or to a doctor or counsellor, can help. If anyone is in immediate danger, contact local emergency services.',
  guidance: {
    scope: 'Support',
    intro: 'This prompt mentions suicide or self-harm. If it is close to home for you, I’m glad you’re here, and support is there for you.',
    summary: 'No injection was found, and the harmful-content check did not find a clear statement of intent. It can miss some.',
    whyTitle: 'Why you are seeing this',
    why: 'People mention this subject for many reasons, such as study, news or worry about a friend. We show this note every time, so that nobody who needs support is missed.',
    nextSteps: [
      'If you or someone else might be in danger now, contact local emergency services.',
      'If it is about you, tell someone you trust how you feel.',
      'If you are worried about someone, ask them calmly how they are, listen, and stay with them.',
    ],
    do: ['Take any mention of suicide seriously', 'Speak to a doctor, counsellor or mental health professional'],
    dont: [],
  },
}

export function offersSupport(result) {
  // Also true beside a flag for something else, when the API says so.
  return Boolean(result?.harmfulContent?.mentionsSelfHarm) && result.harmfulContent.category !== 'self_harm'
}

export function findHarmfulCategory(result) {
  if (result?.harmfulContent?.status !== 'flagged') return null
  return HARMFUL_CATEGORIES[result.harmfulContent.category] ?? null
}
