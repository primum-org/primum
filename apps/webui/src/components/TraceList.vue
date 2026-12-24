<script setup lang="ts">
// The trace of the board as a person reads it: each chain of causes together, the newest
// first. Followed for as long as it is shown.
import { computed, onMounted, onUnmounted } from "vue";

import type { TraceEntry } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import { catalog, t } from "@/i18n";
import { session } from "@/session";
import { followTrace, trace, traceLines, unfollowTrace } from "@/trace";
import { isProblem, traceText } from "@/traceText";

const MS_PER_S = 1000;
const S_PER_MIN = 60;
const MIN_PER_H = 60;
// Indented no deeper than this: a phone has no room for more, and the order still says it.
const MAX_DEPTH = 2;

const lines = computed(() => traceLines(trace.entries));

// What a line shows, worked out once per entry: an entry never changes, and with a full
// trace every new one would otherwise have the thousand before it said and dated again.
interface Shown {
  readonly text: string;
  readonly when: string;
  // For <time datetime>: the instant, or how long after the board started.
  readonly datetime: string;
  readonly problem: boolean;
}
const shown = new WeakMap<TraceEntry, Shown>();

function show(entry: TraceEntry): Shown {
  const known = shown.get(entry);
  if (known !== undefined) return known;
  const made = {
    text: traceText(entry),
    when: when(entry),
    datetime: entry.time ?? `PT${entry.atMs / MS_PER_S}S`,
    problem: isProblem(entry),
  };
  shown.set(entry, made);
  return made;
}

// Made once: making one for every line cost tens of milliseconds a line.
const formats = {
  today: new Intl.DateTimeFormat(catalog().language, { timeStyle: "medium" }),
  other: new Intl.DateTimeFormat(catalog().language, { dateStyle: "short", timeStyle: "medium" }),
};

// The time of day by this device's clock and language, with the day when it is not today;
// on a board that does not know it, how long after the board started.
function when(entry: TraceEntry): string {
  if (entry.time === null) return t("activity.since_start", { time: duration(entry.atMs) });
  const at = new Date(entry.time);
  const today = at.toDateString() === new Date().toDateString();
  return (today ? formats.today : formats.other).format(at);
}

function duration(ms: number): string {
  const seconds = Math.floor(ms / MS_PER_S);
  const minutes = Math.floor(seconds / S_PER_MIN);
  const hours = Math.floor(minutes / MIN_PER_H);
  if (hours > 0) return `${hours} h ${minutes % MIN_PER_H} min`;
  if (minutes > 0) return `${minutes} min ${seconds % S_PER_MIN} s`;
  return `${seconds} s`;
}

onMounted(followTrace);
onUnmounted(unfollowTrace);
</script>

<template>
  <template v-if="trace.run === null">
    <p v-if="session.online" class="secondary">{{ t("activity.trace_waiting") }}</p>
    <p v-else class="secondary">{{ t("activity.trace_offline") }}</p>
  </template>
  <p v-else-if="lines.length === 0" class="secondary">{{ t("activity.trace_empty") }}</p>
  <ol v-else class="trace">
    <!-- An entry and its depth never change: only new lines are made. -->
    <li
      v-for="line in lines" :key="line.entry.number" v-memo="[line.entry, line.depth]" class="trace-entry"
      :class="`depth-${Math.min(line.depth, MAX_DEPTH)}`" :data-number="line.entry.number"
    >
      <AppIcon v-if="show(line.entry).problem" name="s-warn" />
      <p class="trace-text">{{ show(line.entry).text }}</p>
      <time class="trace-time secondary" :datetime="show(line.entry).datetime">{{ show(line.entry).when }}</time>
    </li>
  </ol>
</template>
