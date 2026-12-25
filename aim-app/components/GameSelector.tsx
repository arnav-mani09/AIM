"use client";

import { GameRecord } from "@/lib/teamApi";
import { formatLocalDateTime } from "@/lib/dateTime";

export function selectedGameId(value: string, games: GameRecord[]): number | null {
  return games.find((game) => String(game.id) === value)?.id ?? null;
}

export default function GameSelector({ games, value, onChange, disabled = false }: {
  games: GameRecord[];
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
}) {
  return <label className="flex flex-col gap-2 text-sm">
    Scheduled game (optional)
    <select value={selectedGameId(value, games) === null ? "" : value} onChange={(event) => onChange(event.target.value)} disabled={disabled} className="rounded-xl border border-stroke px-3 py-2 text-ink">
      <option value="">No explicit game — use normal matching</option>
      {games.map((game) => <option key={game.id} value={game.id}>{game.matchup} · {formatLocalDateTime(game.scheduled_at)} · #{game.id}</option>)}
    </select>
  </label>;
}
