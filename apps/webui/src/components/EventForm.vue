<script setup lang="ts">
// One event of a project, folded until it is opened: its name and where it comes from (an
// element of the hardware turning on or off, a button of the phone, a request to the
// board), saved as one change, and the button that deletes its file. The elements offered
// are the inputs, once the board has said which types are; one the file names and the
// project lacks is shown as it is.
import { computed, reactive, watch } from "vue";

import type { IssueBody, KnownHardware, ProjectBody } from "@/api/types";
import { sourceName, triggerName } from "@/automationNames";
import { draftOfEvent, eventOperation, isEventComplete, SOURCES, TRIGGERS, type EventRead } from "@/automations";
import DeleteAsk from "@/components/DeleteAsk.vue";
import MoveTo from "@/components/MoveTo.vue";
import IssueList from "@/components/IssueList.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import { deleteOperation, filesOf, usersOf } from "@/files";
import { driverOf, hardwareFilesOf } from "@/hardware";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  event: EventRead;
  project: ProjectBody;
  known: KnownHardware | null;
  // The problems the project has in this event's file now.
  problems: readonly IssueBody[];
  change: Change;
}>();

const draft = reactive(draftOfEvent(props.event));
const { working, saved, outcome, save } = useSaving(props.change);
watch(
  () => JSON.stringify(props.event),
  () => Object.assign(draft, draftOfEvent(props.event)),
);

// The elements something can happen to: those whose type has triggers. While the board
// has not said what it knows, all of them.
const inputs = computed(() =>
  hardwareFilesOf(props.project)
    .flatMap((file) => file.elements)
    .filter((element) => props.known === null || (driverOf(props.known, element.type)?.triggers ?? []).length > 0),
);
const stray = computed(() => draft.element !== "" && !inputs.value.some((each) => each.id === draft.element));
const named = computed(() => draft.name.trim() !== "");
const complete = computed(() => named.value && isEventComplete(draft));
const operation = computed(() => (complete.value ? eventOperation(props.event, draft) : null));
const able = computed(() => session.online && !working.value && operation.value !== null);
const users = (): string[] => {
  const file = filesOf(props.project).find((each) => each.path === props.event.path);
  return file === undefined ? [] : usersOf(props.project, file);
};

async function submit(): Promise<void> {
  if (operation.value !== null) await save(operation.value);
}
</script>

<template>
  <details class="fold">
    <summary>
      <span class="row-name">{{ event.name || event.path }}</span>
      <span v-if="event.source" class="secondary">{{ sourceName(event.source) }}</span>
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
        <label class="form-field">
          <span>{{ t("automations.source") }}</span>
          <select v-model="draft.source" class="field" :disabled="!session.online">
            <option v-for="source in SOURCES" :key="source" :value="source">{{ sourceName(source) }}</option>
          </select>
        </label>
        <template v-if="draft.source === 'element'">
          <label class="form-field">
            <span>{{ t("automations.element") }}</span>
            <select v-model="draft.element" class="field" :disabled="!session.online">
              <option value="" disabled>{{ t("automations.element_choose") }}</option>
              <option v-if="stray" :value="draft.element">{{ t("sequences.element_unknown") }}</option>
              <option v-for="each in inputs" :key="each.id" :value="each.id">{{ each.name }}</option>
            </select>
            <span v-if="inputs.length === 0">{{ t("automations.no_inputs") }}</span>
          </label>
          <label class="form-field">
            <span>{{ t("automations.trigger") }}</span>
            <select v-model="draft.trigger" class="field" :disabled="!session.online">
              <option v-for="trigger in TRIGGERS" :key="trigger" :value="trigger">{{ triggerName(trigger) }}</option>
            </select>
          </label>
        </template>
        <button
          class="button" type="submit" :disabled="!able"
          :aria-label="t('editor.save_of', { name: event.name })"
        >
          {{ working ? t("editor.saving") : t("editor.save") }}
        </button>
        <SaveOutcome :saved="saved && complete && operation === null" :outcome="outcome" />
      </form>
      <MoveTo :path="event.path" :name="event.name || event.path" :project="project" :change="change" />
      <DeleteAsk
        :name="event.name || event.path" :operation="deleteOperation(event.id)" :users="users"
        :used="t('files.delete_used')" :change="change" :busy="working"
      />
    </div>
  </details>
</template>
