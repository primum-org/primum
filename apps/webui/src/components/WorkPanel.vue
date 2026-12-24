<script setup lang="ts">
// In Primum Studio, under the screens (decision 0063): the problems of the project in
// sight and what the board did, a press away on any screen and out of the way until asked
// for. One at a time; pressing the one shown puts the panel away.
import { computed, ref } from "vue";

import IssueList from "@/components/IssueList.vue";
import TraceList from "@/components/TraceList.vue";
import { t } from "@/i18n";
import { shownProject } from "@/openProjects";

type Shown = "problems" | "trace";

const shown = ref<Shown | null>(null);
const problems = computed(() => shownProject.value?.problems ?? []);

function toggle(which: Shown): void {
  shown.value = shown.value === which ? null : which;
}
</script>

<template>
  <section class="work-panel" :aria-label="t('panel.label')">
    <div class="work-panel-bar">
      <button
        class="work-panel-tab" type="button" :aria-expanded="shown === 'problems'" aria-controls="work-panel-body"
        @click="toggle('problems')"
      >
        {{ t("editor.problems_count", { count: problems.length }) }}
      </button>
      <button
        class="work-panel-tab" type="button" :aria-expanded="shown === 'trace'" aria-controls="work-panel-body"
        @click="toggle('trace')"
      >
        {{ t("activity.trace") }}
      </button>
    </div>
    <div v-if="shown" id="work-panel-body" class="work-panel-body">
      <template v-if="shown === 'problems'">
        <p v-if="shownProject === null" class="secondary">{{ t("panel.no_project") }}</p>
        <p v-else-if="problems.length === 0" class="secondary">{{ t("panel.no_problems") }}</p>
        <IssueList v-else :issues="problems" places />
      </template>
      <!-- There only while it is shown: the trace is followed for as long as it is. -->
      <TraceList v-else />
    </div>
  </section>
</template>
