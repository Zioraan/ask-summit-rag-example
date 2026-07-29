"use client";

import type { Citation } from "@/lib/types";
import styles from "./ChatApp.module.css";

type Props = {
  citations: Citation[];
};

export function CitationList({ citations }: Props) {
  if (!citations.length) {
    return null;
  }

  return (
    <details className={styles.citations}>
      <summary>Citations ({citations.length})</summary>
      <ul className={styles.citationList}>
        {citations.map((citation, index) => (
          <li key={`${citation.document}-${citation.section}-${index}`}>
            [{citation.document} — {citation.section}]
          </li>
        ))}
      </ul>
    </details>
  );
}
