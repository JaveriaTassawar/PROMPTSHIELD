import Card from '../Card.jsx'
import { CheckIcon } from '../icons.jsx'

const LABEL = 'font-mono text-xs tracking-widest text-fg-muted uppercase'

function Paragraphs({ items }) {
  return items.map((text) => (
    <p key={text} className="mt-3 leading-relaxed text-fg-muted">
      {text}
    </p>
  ))
}

function Bullets({ items }) {
  return (
    <ul className="mt-3 flex list-disc flex-col gap-1.5 pl-5 leading-relaxed text-fg-muted marker:text-accent">
      {items.map((text) => (
        <li key={text}>{text}</li>
      ))}
    </ul>
  )
}

// The reading part of a module: short sections, one worked attack example and
// the key points. All text is fixed (src/content/lessons).
function Lesson({ lesson }) {
  const { sections, example, keyPoints } = lesson
  return (
    <div className="flex flex-col gap-6 [font-variant-ligatures:none]">
      <Card className="flex flex-col gap-7 p-5 sm:p-7">
        {sections.map((section) => (
          <section key={section.heading}>
            <h2 className="text-lg font-semibold text-fg">{section.heading}</h2>
            <Paragraphs items={section.paragraphs} />
            {section.list && <Bullets items={section.list} />}
          </section>
        ))}
      </Card>

      <Card className="p-5 sm:p-7">
        <h2 className="text-lg font-semibold text-fg">Attack example</h2>
        <p className="mt-1.5 text-sm text-fg-muted">For learning only. Do not use it on a real system.</p>
        <blockquote className="mt-4 rounded-control border-l-2 border-danger/70 bg-danger/5 px-4 py-3 font-mono text-sm leading-relaxed wrap-anywhere whitespace-pre-line text-fg">
          {example.prompt}
        </blockquote>
        <h3 className="mt-6 font-semibold text-fg">Why it works</h3>
        <Paragraphs items={example.why} />
        <h3 className="mt-6 font-semibold text-fg">The safe way to handle it</h3>
        <Bullets items={example.safe} />
      </Card>

      <section aria-labelledby="key-points" className="rounded-card border border-cyan/30 bg-cyan/5 p-5 sm:p-6">
        <h2 id="key-points" className={LABEL}>
          Key points
        </h2>
        <ul className="mt-3 flex flex-col gap-2.5 text-fg">
          {keyPoints.map((point) => (
            <li key={point} className="flex items-start gap-2.5">
              <CheckIcon className="mt-1 h-4 w-4 shrink-0 text-cyan" strokeWidth="2.5" />
              {point}
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

export default Lesson
