"use client";

import type { FormEvent } from "react";
import styles from "./ChatApp.module.css";

type Props = {
  value: string;
  loading: boolean;
  onChange: (value: string) => void;
  onSubmit: () => void;
};

export function Composer({ value, loading, onChange, onSubmit }: Props) {
  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    onSubmit();
  }

  return (
    <form className={styles.composer} onSubmit={handleSubmit}>
      <div className={styles.composerRow}>
        <textarea
          className={styles.input}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder="Ask about schedule, tickets, workshops, venue…"
          disabled={loading}
          rows={3}
          maxLength={1000}
          aria-label="Conference question"
        />
        <button className={styles.send} type="submit" disabled={loading || !value.trim()}>
          {loading ? "Asking…" : "Ask"}
        </button>
      </div>
      <p className={styles.hint}>
        Answers use only the Ask Summit knowledge base. History clears on reload.
      </p>
    </form>
  );
}
