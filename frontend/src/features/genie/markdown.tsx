import ReactMarkdown, { type Components } from 'react-markdown'
import remarkBreaks from 'remark-breaks'
import remarkGfm from 'remark-gfm'

const Heading: Components['h1'] = ({ children }) => <h4 className="font-bold">{children}</h4>

const COMPONENTS: Components = {
  h1: Heading, h2: Heading, h3: Heading, h4: Heading, h5: Heading, h6: Heading,
  ul: ({ children }) => <ul className="list-disc space-y-1 pl-5">{children}</ul>,
  ol: ({ children, start }) => <ol start={start} className="list-decimal space-y-1 pl-6">{children}</ol>,
  blockquote: ({ children }) => <blockquote className="border-l-4 border-border pl-3">{children}</blockquote>,
  hr: () => <hr className="border-border" />,
  code: ({ children }) => <code className="rounded bg-muted px-1 py-0.5 text-[0.9em]">{children}</code>,
  pre: ({ children }) => <pre className="overflow-x-auto rounded-lg bg-muted p-2">{children}</pre>,
  table: ({ children }) => <div className="overflow-x-auto"><table className="text-left">{children}</table></div>,
  th: ({ children }) => <th className="border-b border-border py-1 pr-4 font-bold">{children}</th>,
  td: ({ children }) => <td className="border-b border-border py-1 pr-4 align-top">{children}</td>,
}

/**
 * Genie's words, with their formatting.
 *
 * Links and pictures are left out, because a restaurant's text could trick a model into writing one.
 * A link keeps its words. HTML is shown as plain text.
 */
export function Markdown({ text }: { text: string }) {
  return (
    <div className="max-w-[92%] space-y-2 wrap-anywhere">
      <ReactMarkdown
        remarkPlugins={[[remarkGfm, { singleTilde: false }], remarkBreaks]}
        disallowedElements={['a', 'img', 'input']}
        unwrapDisallowed
        components={COMPONENTS}
      >
        {text}
      </ReactMarkdown>
    </div>
  )
}
