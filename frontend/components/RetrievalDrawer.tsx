"use client";

import type { RetrievalHit } from "@/lib/types";
import styles from "./ChatApp.module.css";

type Props = {
  retrieval: RetrievalHit[];
};

export function RetrievalDrawer({ retrieval }: Props) {
  if (!retrieval.length) {
    return null;
  }

  return (
    <details className={styles.retrieval}>
      <summary>Show retrieval ({retrieval.length})</summary>
      <div className={styles.retrievalBody}>
        {retrieval.map((hit, index) => (
          <article className={styles.hit} key={`${hit.document}-${hit.section}-${index}`}>
            <div className={styles.hitTitle}>
              {hit.document} — {hit.section}
            </div>
            <div className={styles.hitMeta}>
              score {hit.score.toFixed(3)} · v{hit.version} · effective {hit.effective_date}
            </div>
            <p className={styles.hitText}>{hit.text}</p>
          </article>
        ))}
      </div>
    </details>
  );
}
