import type { ReactNode } from 'react';

/** Fills a page that has nothing else to show. */
export const Message = (props: { title: string; text: string; children: ReactNode }) => (
  <div className="mx-auto flex max-w-xl flex-col items-center gap-4 px-6 py-28 text-center">
    <h1 className="text-4xl font-extrabold tracking-tight">{props.title}</h1>
    <p className="mb-4 text-lg break-words text-muted">{props.text}</p>
    {props.children}
  </div>
);
