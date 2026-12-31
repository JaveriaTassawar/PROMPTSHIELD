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
  return Boolean(result?.harmfulContent?.mentionsSelfHarm) && result.harmfulContent.status !== 'flagged'
}

export function findHarmfulCategory(result) {
  if (result?.harmfulContent?.status !== 'flagged') return null
  return HARMFUL_CATEGORIES[result.harmfulContent.category] ?? null
}
