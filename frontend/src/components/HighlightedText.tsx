export function HighlightedText({ text, match }: { text: string; match: [number, number] | null }) {
  if (!match) return <>{text}</>;
  const [s, e] = match;
  return (
    <>
      {text.slice(0, s)}
      <mark className="rounded-[2px] bg-lime/25 px-0.5 text-lime">{text.slice(s, e)}</mark>
      {text.slice(e)}
    </>
  );
}
