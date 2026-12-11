<script setup lang="ts">
// The sequences of the folder that is chosen, each a link to its own page and the list
// ending with the form that makes a new one there; or the one the address names, whatever
// its folder, on the screen that edits it. An address that names no sequence of the
// project says so above the list.
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import type { KnownHardware, ProjectBody } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import NamedFileCreate from "@/components/NamedFileCreate.vue";
import SequenceEditor from "@/components/SequenceEditor.vue";
import { folderOf } from "@/files";
import { t } from "@/i18n";
import { issuesAt } from "@/project";
import type { Change } from "@/saving";
import { sequencesOf, type SequenceRead } from "@/sequences";

const props = defineProps<{
  project: ProjectBody;
  known: KnownHardware | null;
  folder: string;
  item: string | null;
  change: Change;
}>();

const sequences = computed(() => sequencesOf(props.project));
const shown = computed(() => sequences.value.filter((each) => folderOf(each.path) === props.folder));
const opened = computed(() => sequences.value.find((each) => each.id === props.item) ?? null);
// The one that was open and is no more (deleted from its own page, most likely): the
// address still names it, and that is no news to whoever saw it go.
const gone = ref<string | null>(null);
watch(opened, (now, before) => {
  if (now === null && before !== null) gone.value = before.id;
});
const clipsOf = (sequence: SequenceRead): number => sequence.tracks.reduce((count, track) => count + track.clips.length, 0);
const problemsOf = (sequence: SequenceRead): number => issuesAt(props.project.problems, sequence.path).length;
</script>

<template>
  <div class="part-shown">
    <SequenceEditor
      v-if="opened" :key="opened.id" :sequence="opened" :sequences="sequences" :project="project" :known="known"
      :change="change"
    />
    <section v-else class="list" aria-labelledby="sequences-part-heading">
      <h2 id="sequences-part-heading">{{ t("editor.part_sequences") }}</h2>
      <p v-if="item && item !== gone" class="notice notice-warning" role="status">
        <AppIcon name="s-warn" />
        <span class="notice-text">{{ t("sequences.not_here") }}</span>
      </p>
      <p v-if="shown.length === 0" class="secondary">{{ t("sequences.none") }}</p>
      <ul v-else>
        <li v-for="sequence in shown" :key="sequence.id" class="row">
          <RouterLink
            class="row-link" :to="{ name: 'project', params: { id: project.id, part: 'sequences', item: sequence.id } }"
          >
            <AppIcon name="u-seq" />
            <span class="row-name">
              <span>{{ sequence.name || sequence.path }}</span>
              <span class="secondary">
                {{ sequence.parameters.length > 0 ? t("sequences.component") : t("sequences.clips_count", { count: clipsOf(sequence) }) }}
              </span>
              <span v-if="problemsOf(sequence) > 0" class="secondary">
                {{ t("editor.problems_count", { count: problemsOf(sequence) }) }}
              </span>
            </span>
            <AppIcon name="u-chev" />
          </RouterLink>
        </li>
      </ul>
      <div class="folds">
        <NamedFileCreate :key="folder" kind="sequence" :folder="folder" :change="change" />
      </div>
    </section>
  </div>
</template>
