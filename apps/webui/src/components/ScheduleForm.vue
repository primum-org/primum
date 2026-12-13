<script setup lang="ts">
// One schedule of a project, folded until it is opened: its name, its times (some days at
// an hour) and its windows (some days from an hour to another), saved as one change, and
// the button that deletes its file. A time or a window has no id: the form holds each
// list whole, and sends it whole when anything in it differs.
import { computed, reactive, watch } from "vue";

import type { IssueBody, ProjectBody } from "@/api/types";
import {
  draftOfSchedule,
  isScheduleComplete,
  newTime,
  newWindow,
  scheduleOperation,
  type ScheduleRead,
} from "@/automations";
import DaysField from "@/components/DaysField.vue";
import DeleteAsk from "@/components/DeleteAsk.vue";
import InfoHint from "@/components/InfoHint.vue";
import MoveTo from "@/components/MoveTo.vue";
import IssueList from "@/components/IssueList.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import { deleteOperation, filesOf, usersOf } from "@/files";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  schedule: ScheduleRead;
  project: ProjectBody;
  // The problems the project has in this schedule's file now.
  problems: readonly IssueBody[];
  change: Change;
}>();

const draft = reactive(draftOfSchedule(props.schedule));
const { working, saved, outcome, save } = useSaving(props.change);
watch(
  () => JSON.stringify(props.schedule),
  () => Object.assign(draft, draftOfSchedule(props.schedule)),
);

const named = computed(() => draft.name.trim() !== "");
const complete = computed(() => named.value && isScheduleComplete(draft));
const operation = computed(() => (complete.value ? scheduleOperation(props.schedule, draft) : null));
const able = computed(() => session.online && !working.value && operation.value !== null);
const users = (): string[] => {
  const file = filesOf(props.project).find((each) => each.path === props.schedule.path);
  return file === undefined ? [] : usersOf(props.project, file);
};

async function submit(): Promise<void> {
  if (operation.value !== null) await save(operation.value);
}
</script>

<template>
  <details class="fold">
    <summary>
      <span class="row-name">{{ schedule.name || schedule.path }}</span>
      <span class="secondary">
        {{ t("automations.schedule_counts", { times: schedule.times.length, windows: schedule.windows.length }) }}
      </span>
      <span v-if="problems.length > 0" class="secondary fold-problems">
        {{ t("editor.problems_count", { count: problems.length }) }}
      </span>
    </summary>
    <div class="form form-wide">
      <form class="form form-wide" @submit.prevent="submit">
        <IssueList v-if="problems.length > 0" :issues="problems" />
        <label class="form-field">
          <span>{{ t("values.name") }}</span>
          <input v-model="draft.name" class="field" type="text" autocomplete="off" :disabled="!session.online">
          <span v-if="!named">{{ t("values.name_needed") }}</span>
        </label>

        <div class="headed">
          <h4>{{ t("automations.times") }}</h4>

          <InfoHint :about="t('automations.times')" :text="t('automations.times_hint')" />
        </div>
        <fieldset v-for="(time, index) in draft.times" :key="index" class="argument">
          <legend>{{ t("automations.time_number", { number: index + 1 }) }}</legend>
          <DaysField v-model="time.days" :disabled="!session.online" />
          <label class="form-field">
            <span>{{ t("automations.at") }}</span>
            <input v-model="time.at" class="field" type="time" :disabled="!session.online">
          </label>
          <button
            class="button" type="button" :disabled="!session.online"
            :aria-label="t('automations.remove_time', { number: index + 1 })" @click="draft.times.splice(index, 1)"
          >
            {{ t("automations.remove") }}
          </button>
        </fieldset>
        <button class="button" type="button" :disabled="!session.online" @click="draft.times.push(newTime())">
          {{ t("automations.add_time") }}
        </button>

        <div class="headed">
          <h4>{{ t("automations.windows") }}</h4>

          <InfoHint :about="t('automations.windows')" :text="t('automations.windows_hint')" />
        </div>
        <fieldset v-for="(window, index) in draft.windows" :key="index" class="argument">
          <legend>{{ t("automations.window_number", { number: index + 1 }) }}</legend>
          <DaysField v-model="window.days" :disabled="!session.online" />
          <label class="form-field">
            <span>{{ t("automations.from") }}</span>
            <input v-model="window.from" class="field" type="time" :disabled="!session.online">
          </label>
          <label class="form-field">
            <span>{{ t("automations.to") }}</span>
            <input v-model="window.to" class="field" type="time" :disabled="!session.online">
          </label>
          <button
            class="button" type="button" :disabled="!session.online"
            :aria-label="t('automations.remove_window', { number: index + 1 })" @click="draft.windows.splice(index, 1)"
          >
            {{ t("automations.remove") }}
          </button>
        </fieldset>
        <button class="button" type="button" :disabled="!session.online" @click="draft.windows.push(newWindow())">
          {{ t("automations.add_window") }}
        </button>

        <p v-if="!isScheduleComplete(draft)" class="secondary">{{ t("automations.schedule_incomplete") }}</p>
        <button
          class="button" type="submit" :disabled="!able"
          :aria-label="t('editor.save_of', { name: schedule.name })"
        >
          {{ working ? t("editor.saving") : t("editor.save") }}
        </button>
        <SaveOutcome :saved="saved && complete && operation === null" :outcome="outcome" />
      </form>
      <MoveTo :path="schedule.path" :name="schedule.name || schedule.path" :project="project" :change="change" />
      <DeleteAsk
        :name="schedule.name || schedule.path" :operation="deleteOperation(schedule.id)" :users="users"
        :used="t('files.delete_used')" :change="change" :busy="working"
      />
    </div>
  </details>
</template>
