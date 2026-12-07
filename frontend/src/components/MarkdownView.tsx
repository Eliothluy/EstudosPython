import ReactMarkdown, { type Components } from 'react-markdown';
import rehypeKatex from 'rehype-katex';
import remarkMath from 'remark-math';
import 'katex/dist/katex.min.css';

export interface MarkdownViewProps {
  content: string;
  className?: string;
}

const markdownComponents: Components = {
  pre({ children, ...props }) {
    return (
      <pre tabIndex={0} {...props}>
        {children}
      </pre>
    );
  },
  table({ children, ...props }) {
    return (
      <div className="table-scroll" tabIndex={0}>
        <table className="data-table" {...props}>
          {children}
        </table>
      </div>
    );
  },
  a({ href, children, ...props }) {
    const isExternal = typeof href === 'string' && /^https?:\/\//i.test(href);
    return (
      <a
        href={href}
        target={isExternal ? '_blank' : undefined}
        rel={isExternal ? 'noopener noreferrer' : undefined}
        {...props}
      >
        {children}
      </a>
    );
  },
};

export function MarkdownView({ content, className }: MarkdownViewProps) {
  const classes = className ? `markdown-body ${className}` : 'markdown-body';

  return (
    <div className={classes}>
      <ReactMarkdown
        remarkPlugins={[remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={markdownComponents}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
