import ReactMarkdown from "react-markdown";

/**
 * Renders user-authored Markdown. react-markdown never renders raw HTML by default, so job
 * descriptions cannot inject markup; links open safely in a new tab.
 */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="grid gap-3 text-sm leading-relaxed [&_h1]:text-lg [&_h1]:font-semibold [&_h2]:text-base [&_h2]:font-semibold [&_h3]:font-semibold [&_li]:ml-5 [&_ol]:list-decimal [&_ul]:list-disc [&_a]:underline">
      <ReactMarkdown
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noopener noreferrer nofollow">
              {children}
            </a>
          ),
        }}
      >
        {children || "_No description provided._"}
      </ReactMarkdown>
    </div>
  );
}
