<script setup lang="ts">
// One sequence of a project, on a page of its own: what it does over time, drawn and
// played from the preview the board works out; what it says of itself; and its clips,
// track by track, each a form, ending with the one that makes a new clip. Tracks are not
// made or deleted: one is there while its element has a clip (decision 0048). What it
// includes (blocks) and what it takes (parameters) is shown, and changed in its file. The
// sequence itself is taken to another folder, or out of the project, from here.
import { computed } from "vue";
import { RouterLink } from "vue-router";

import type { KnownHardware, ProjectBody } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import ClipForm from "@/components/ClipForm.vue";
import DeleteAsk from "@/components/DeleteAsk.vue";
import InfoHint from "@/components/InfoHint.vue";
import IssueList from "@/components/IssueList.vue";
import MoveTo from "@/components/MoveTo.vue";
import SequenceForm from "@/components/SequenceForm.vue";
import SequencePreview from "@/components/SequencePreview.vue";
import { deleteOperation, filesOf, usersOf } from "@/files";
import { hardwareFilesOf } from "@/hardware";
import { t } from "@/i18n";
import { isType, issuesAt } from "@/project";
import type { Change } from "@/saving";
import { namesFor, secondsText, trackColor, type BlockRead, type ClipRead, type SequenceRead, type TrackRead } from "@/sequences";
import { typeName } from "@/valueTypes";

const props = defineProps<{
  sequence: SequenceRead;
  // Every sequence of the project: a block names the one it includes.
  sequences: readonly SequenceRead[];
  project: ProjectBody;
  known: KnownHardware | null;
  change: Change;
}>();

const users = (): string[] => {
  const file = filesOf(props.project).find((each) => each.path === props.sequence.path);
  return file === undefined ? [] : usersOf(props.project, file);
};
const elements = computed(() => hardwareFilesOf(props.project).flatMap((file) => file.elements));
const names = computed(() => namesFor(props.project, props.sequence.id));
const clips = computed(() => props.sequence.tracks.flatMap((track) => track.clips));
// The problems of the file that are of no clip shown below: each clip says its own.
const problems = computed(() =>
  issuesAt(props.project.problems, props.sequence.path).filter(
    (issue) => !clips.value.some((clip) => issuesAt([issue], clip.path, clip.pointer).length > 0),
  ),
);

// A form is of its clip, whatever its place in the file: when a clip before it is deleted,
// or a whole track before its own goes with its last clip, it stays as it was, open or not
// and with what was being typed. Two with one id (a file made by hand) are told apart by
// their place.
function keyOf(clip: ClipRead): string {
  const twin = clips.value.some((other) => other.id === clip.id && other.pointer !== clip.pointer);
  return twin ? clip.id + clip.pointer : clip.id;
}

// A track is of its element, wherever it is among the others. Two of one element (a file
// made by hand) are told apart by their place.
function trackKey(track: TrackRead, place: number): string {
  const twin = props.sequence.tracks.some((other, at) => other.element === track.element && at !== place);
  return twin ? `${track.element}/${place}` : track.element;
}

/** What a track is of: an element of the project, or an element the sequence takes. */
function elementName(id: string): string {
  const named = elements.value.find((each) => each.id === id)?.name ?? props.sequence.parameters.find((each) => each.id === id)?.name;
  return named ?? t("sequences.element_unknown");
}

const included = (block: BlockRead): SequenceRead | null => props.sequences.find((each) => each.id === block.sequence) ?? null;
const parameterType = (type: string): string => (type === "element" ? t("sequences.parameter_element") : isType(type) ? typeName(type) : type);
</script>

<template>
  <RouterLink class="link" :to="{ name: 'project', params: { id: project.id, part: 'sequences', item: '' } }">
    <AppIcon name="u-back" />
    <span>{{ t("sequences.all") }}</span>
  </RouterLink>
  <section class="list" aria-labelledby="sequence-name">
    <h2 id="sequence-name" class="file-heading">{{ sequence.name || sequence.path }}</h2>
    <p class="secondary">{{ sequence.path }}</p>
    <IssueList v-if="problems.length > 0" :issues="problems" />
  </section>

  <SequencePreview :project="project" :sequence="sequence" :element-name="elementName" />

  <section class="list" aria-labelledby="sequence-about">
    <h2 id="sequence-about">{{ t("sequences.about") }}</h2>
    <SequenceForm :sequence="sequence" :change="change" />
    <MoveTo :path="sequence.path" :name="sequence.name || sequence.path" :project="project" :change="change" />
    <DeleteAsk
      :name="sequence.name || sequence.path" :operation="deleteOperation(sequence.id)" :users="users"
      :used="t('files.delete_used')" :change="change"
    />
  </section>

  <section class="list" aria-labelledby="sequence-clips">
    <h2 id="sequence-clips">{{ t("sequences.clips") }}</h2>
    <p v-if="clips.length === 0" class="secondary">{{ t("sequences.no_clips") }}</p>
    <template v-for="(track, index) in sequence.tracks" :key="trackKey(track, index)">
      <h3 class="track-heading">
        <span class="track-mark" :style="{ '--track': trackColor(index) }">{{ index + 1 }}</span>
        <span>{{ elementName(track.element) }}</span>
      </h3>
      <div class="folds">
        <ClipForm
          v-for="clip in track.clips" :key="keyOf(clip)" :clip="clip" :file="sequence.id" :elements="elements"
          :known="known" :names="names" :problems="issuesAt(project.problems, clip.path, clip.pointer)" :change="change"
        />
      </div>
    </template>
    <div class="folds">
      <ClipForm
        :clip="null" :file="sequence.id" :elements="elements" :known="known" :names="names" :problems="[]"
        :change="change"
      />
    </div>
    <p v-if="known === null" class="secondary">{{ t("sequences.unknown") }}</p>
  </section>

  <section v-if="sequence.blocks.length > 0" class="list" aria-labelledby="sequence-blocks">
    <div class="headed">
      <h2 id="sequence-blocks">{{ t("sequences.blocks") }}</h2>
      <InfoHint :about="t('sequences.blocks')" :text="t('sequences.blocks_note')" />
    </div>
    <ul>
      <li v-for="block in sequence.blocks" :key="block.id" class="row">
        <RouterLink
          v-if="included(block)" class="row-link"
          :to="{ name: 'project', params: { id: project.id, part: 'sequences', item: included(block)?.id } }"
        >
          <AppIcon name="u-seq" />
          <span class="row-name">
            <span>{{ included(block)?.name }}</span>
            <span v-if="block.atMs !== null" class="secondary">{{ t("sequences.block_at", { start: secondsText(block.atMs) }) }}</span>
          </span>
          <AppIcon name="u-chev" />
        </RouterLink>
        <span v-else class="row-name">{{ t("sequences.block_unknown") }}</span>
      </li>
    </ul>
  </section>

  <section v-if="sequence.parameters.length > 0" class="list" aria-labelledby="sequence-parameters">
    <div class="headed">
      <h2 id="sequence-parameters">{{ t("sequences.parameters") }}</h2>
      <InfoHint :about="t('sequences.parameters')" :text="t('sequences.parameters_note')" />
    </div>
    <ul>
      <li v-for="parameter in sequence.parameters" :key="parameter.id" class="row">
        <span class="row-name">{{ parameter.name }}</span>
        <span class="secondary">{{ parameterType(parameter.type) }}</span>
      </li>
    </ul>
  </section>
</template>
