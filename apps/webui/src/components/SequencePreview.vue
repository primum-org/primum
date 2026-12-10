<script setup lang="ts">
// What a sequence does over time, drawn and played: the level of each element it
// commands, a line for each, with a cursor that moves at the speed of the clock, stops
// and is dragged. The board works it out (docs/specs/preview.md) and moves nothing; it is
// asked for again after every change of the project. A project with errors has none, and
// says where its problems are; a component has none either, since nothing starts it alone.
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { api, ApiError } from "@/api/client";
import type { IssueBody, PreviewBody, ProjectBody } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import IssueList from "@/components/IssueList.vue";
import ProblemNotice from "@/components/ProblemNotice.vue";
import { t } from "@/i18n";
import { CHART_BOX, CHART_HEIGHT, cursorAt, levelAt, lineOf, played } from "@/preview";
import { problemOfAsking, type Problem } from "@/problem";
import { secondsText, trackColor, type SequenceRead } from "@/sequences";
import { forgotten, session } from "@/session";

const REFUSED = "project.preview_refused";
const WHOLE = 100;
// The time that runs while it plays is said to the tenth: more would only flicker.
const PLAYED_DIGITS = 1;

const props = defineProps<{ project: ProjectBody; sequence: SequenceRead; elementName: (id: string) => string }>();

const preview = ref<PreviewBody | null>(null);
const refused = ref<readonly IssueBody[]>([]);
const problem = ref<Problem | null>(null);
const isComponent = computed(() => props.sequence.parameters.length > 0);
const askable = computed(() => props.project.valid && !isComponent.value);
// How many times it was asked for: an answer to a question before the last one is dropped.
let asked = 0;

async function ask(): Promise<void> {
  const mine = ++asked;
  try {
    const answer = await api.preview(props.project.id, props.sequence.id);
    // Of another revision than the project shown: the project is being read again, and
    // its preview is asked for then.
    if (mine !== asked || answer.revision !== props.project.revision) return;
    preview.value = answer;
    refused.value = [];
    problem.value = null;
    moveTo(Math.min(atMs.value, answer.durationMs));
  } catch (failure) {
    if (mine !== asked) return;
    if (failure instanceof ApiError && failure.unpaired) {
      await forgotten(false);
      return;
    }
    forget();
    if (failure instanceof ApiError && failure.code === REFUSED) {
      refused.value = failure.issues;
      return;
    }
    // Out of reach is said above every screen already.
    const asking = problemOfAsking(failure);
    problem.value = asking === "offline" ? null : asking;
  }
}

function forget(): void {
  stop();
  preview.value = null;
  refused.value = [];
  problem.value = null;
}

// --- Playing -----------------------------------------------------------------------------

const atMs = ref(0);
const playing = ref(false);
let frame: number | null = null;
// Where playing started from, and when by the clock.
let fromMs = 0;
let since = 0;

function tick(now: number): void {
  if (preview.value === null) return;
  const step = played(preview.value, fromMs, now - since);
  atMs.value = step.atMs;
  if (step.ended) stop();
  else frame = requestAnimationFrame(tick);
}

function play(): void {
  if (preview.value === null) return;
  moveTo(atMs.value >= preview.value.durationMs ? 0 : atMs.value);
  playing.value = true;
  frame = requestAnimationFrame(tick);
}

function stop(): void {
  playing.value = false;
  if (frame !== null) cancelAnimationFrame(frame);
  frame = null;
}

/** Put the cursor at an instant; playing goes on from there. */
function moveTo(ms: number): void {
  atMs.value = ms;
  fromMs = ms;
  since = performance.now();
}

onBeforeUnmount(stop);

watch(
  [() => props.project.revision, () => props.sequence.id, askable, () => session.online],
  ([, , able, online]) => {
    if (!able) {
      asked += 1;
      forget();
    } else if (online) void ask();
  },
  { immediate: true },
);

const cursor = computed({ get: () => Math.round(atMs.value), set: moveTo });
const duration = computed(() => preview.value?.durationMs ?? 0);
const fill = computed(() => (duration.value === 0 ? 0 : (atMs.value / duration.value) * WHOLE));

// The colour of an element is the one of its track in the list of clips below; one that
// only an included sequence commands comes after them.
function colorOf(element: string, place: number): string {
  const track = props.sequence.tracks.findIndex((each) => each.element === element);
  return trackColor(track === -1 ? props.sequence.tracks.length + place : track);
}
</script>

<template>
  <section class="list" aria-labelledby="preview-heading">
    <h2 id="preview-heading">{{ t("preview.heading") }}</h2>
    <p v-if="isComponent" class="secondary">{{ t("preview.component") }}</p>
    <template v-else-if="!project.valid">
      <p class="notice notice-warning" role="status">
        <AppIcon name="s-warn" />
        <span class="notice-text">{{ t("preview.invalid") }}</span>
      </p>
      <RouterLink class="link" :to="{ name: 'project', params: { id: project.id, part: '', item: '' } }">
        {{ t("preview.to_problems") }}
      </RouterLink>
    </template>
    <ProblemNotice v-else-if="problem" :problem="problem" />
    <IssueList v-else-if="refused.length > 0" :issues="refused" places />
    <p v-else-if="preview === null" class="secondary">{{ t("preview.asking") }}</p>
    <p v-else-if="preview.elements.length === 0" class="secondary">{{ t("preview.nothing") }}</p>
    <template v-else>
      <div class="transport">
        <button class="button" type="button" :disabled="duration === 0" @click="playing ? stop() : play()">
          <AppIcon :name="playing ? 'i-pause' : 'i-play'" />
          <span>{{ playing ? t("preview.pause") : t("preview.play") }}</span>
        </button>
        <output class="transport-time">
          {{ t("preview.at", { at: secondsText(cursor, PLAYED_DIGITS), total: secondsText(duration) }) }}
        </output>
      </div>
      <input
        v-model.number="cursor" class="level-slider" type="range" min="0" :max="duration" step="1" :disabled="duration === 0"
        :aria-label="t('preview.cursor')" :style="{ '--fill': `${fill}%` }"
      >
      <ul class="preview-tracks">
        <li
          v-for="(element, place) in preview.elements" :key="element.element" class="preview-track"
          :style="{ '--track': colorOf(element.element, place) }"
        >
          <p class="preview-name">
            <span>{{ elementName(element.element) }}</span>
            <output class="level-value">{{ t("output.level", { level: Math.round(levelAt(element, atMs)) }) }}</output>
          </p>
          <svg
            class="preview-chart" :viewBox="CHART_BOX" preserveAspectRatio="none" role="img"
            :aria-label="t('preview.chart_of', { name: elementName(element.element) })"
          >
            <polyline class="preview-line" :points="lineOf(element, duration)" />
            <line class="preview-cursor" :x1="cursorAt(atMs, duration)" :x2="cursorAt(atMs, duration)" y1="0" :y2="CHART_HEIGHT" />
          </svg>
        </li>
      </ul>
      <p class="secondary">{{ preview.holds ? t("preview.holds") : t("preview.ends") }}</p>
      <p v-for="variable in preview.variables" :key="variable.id" class="secondary">
        {{ t("preview.variable", { name: variable.name, value: String(variable.value) }) }}
      </p>
    </template>
  </section>
</template>
