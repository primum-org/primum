<script setup lang="ts">
// The sequences of a project: all of them, each a link to its own page, or the one the
// address names, on the screen that edits it. A project without a `.sec` file says where
// one is made; an address that names no sequence of the project says so above the list.
import { computed } from "vue";
import { RouterLink } from "vue-router";

import type { KnownHardware, ProjectBody } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import SequenceEditor from "@/components/SequenceEditor.vue";
import { t } from "@/i18n";
import { issuesAt } from "@/project";
import type { Change } from "@/saving";
import { sequencesOf, type SequenceRead } from "@/sequences";

const props = defineProps<{ project: ProjectBody; known: KnownHardware | null; item: string | null; change: Change }>();

const sequences = computed(() => sequencesOf(props.project));
const opened = computed(() => sequences.value.find((each) => each.id === props.item) ?? null);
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
      <p v-if="item" class="notice notice-warning" role="status">
        <AppIcon name="s-warn" />
        <span class="notice-text">{{ t("sequences.not_here") }}</span>
      </p>
      <template v-if="sequences.length === 0">
        <p class="secondary">{{ t("sequences.no_file") }}</p>
        <RouterLink class="link" :to="{ name: 'project', params: { id: project.id, part: 'files', item: '' } }">
          {{ t("values.to_files") }}
        </RouterLink>
      </template>
      <ul v-else>
        <li v-for="sequence in sequences" :key="sequence.id" class="row">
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
    </section>
  </div>
</template>
