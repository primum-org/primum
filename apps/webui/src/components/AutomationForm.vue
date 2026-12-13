<script setup lang="ts">
// One automation of a project, folded until it is opened: its name, whether it is in use,
// what starts it (events and schedules), the schedules that must be open, its condition
// and what it does, step by step, saved as one change, and the button that deletes its
// file; or, with no automation, the form that makes a new one, which needs from the start
// something to start it and one thing to do. What it lists has no id: the form holds each
// list whole and sends it whole. The names offered for its condition and its variables
// are the ones the board says its folder sees; the board reads the condition, and says
// under it what it could not read.
import { computed, reactive, ref, useId, watch } from "vue";

import type { IssueBody, ProjectBody } from "@/api/types";
import {
  automationOperation,
  createAutomation,
  draftOfAutomation,
  emptyAutomation,
  isActionComplete,
  isAutomationComplete,
  moved,
  namesSeenIn,
  newAction,
  type AutomationRead,
  type EventRead,
  type ScheduleRead,
} from "@/automations";
import ActionFields from "@/components/ActionFields.vue";
import AppIcon from "@/components/AppIcon.vue";
import DeleteAsk from "@/components/DeleteAsk.vue";
import InfoHint from "@/components/InfoHint.vue";
import MoveTo from "@/components/MoveTo.vue";
import IssueList from "@/components/IssueList.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import ToggleField from "@/components/ToggleField.vue";
import { deleteOperation, filesOf, folderOf, usersOf } from "@/files";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import type { SequenceRead } from "@/sequences";
import { session } from "@/session";

const CONDITION = "/if";

const props = defineProps<{
  // The automation; null for the form that makes a new one, in `folder`.
  automation: AutomationRead | null;
  folder: string;
  project: ProjectBody;
  events: readonly EventRead[];
  schedules: readonly ScheduleRead[];
  sequences: readonly SequenceRead[];
  // The problems the project has in this automation's file now.
  problems: readonly IssueBody[];
  change: Change;
}>();

const starting = () => (props.automation === null ? emptyAutomation() : draftOfAutomation(props.automation));
const draft = reactive(starting());
// Where a new one goes: its file is named from its name.
const { working, saved, outcome, save } = useSaving(props.change);
watch(
  () => JSON.stringify(props.automation),
  () => Object.assign(draft, starting()),
);
// The one last asked for was made and nothing was typed since.
const fresh = ref(false);

const names = computed(() =>
  namesSeenIn(props.project, props.automation === null ? props.folder : folderOf(props.automation.path)),
);
// What may start it: every event and schedule, and what the file names that is neither.
const starters = computed(() => [
  ...props.events.map((each) => ({ id: each.id, name: each.name || each.path, kind: t("files.kind_event") })),
  ...props.schedules.map((each) => ({ id: each.id, name: each.name || each.path, kind: t("files.kind_schedule") })),
]);
const strayStarters = computed(() => draft.when.filter((id) => !starters.value.some((each) => each.id === id)));
const strayWindows = computed(() => draft.during.filter((id) => !props.schedules.some((each) => each.id === id)));
// The problems of its condition go under it; the rest, above the form.
const conditionProblems = computed(() => props.problems.filter((issue) => issue.pointer === CONDITION));
const otherProblems = computed(() => props.problems.filter((issue) => issue.pointer !== CONDITION));

const named = computed(() => draft.name.trim() !== "");
const complete = computed(() => named.value && isAutomationComplete(draft));
const operation = computed(() => {
  if (!complete.value) return null;
  return props.automation === null ? createAutomation(props.folder, draft) : automationOperation(props.automation, draft);
});
const able = computed(() => session.online && !working.value && operation.value !== null);
const users = (): string[] => {
  const file = filesOf(props.project).find((each) => each.path === props.automation?.path);
  return file === undefined ? [] : usersOf(props.project, file);
};

function addName(name: string): void {
  const written = draft.condition.trimEnd();
  draft.condition = written === "" ? name : `${written} ${name}`;
  fresh.value = false;
}

async function submit(): Promise<void> {
  if (operation.value === null) return;
  await save(operation.value);
  if (props.automation !== null) return;
  // Made: the form is ready for another, in the same folder.
  if (saved.value) Object.assign(draft, emptyAutomation());
  fresh.value = saved.value;
}

// A field with help next to its name is tied to that name by id, since the icon is beside
// the label, not in it; the group of schedules is named by its text alone.
const conditionField = useId();
const duringName = useId();
</script>

<template>
  <details class="fold" :class="{ 'fold-new': automation === null }">
    <summary>
      <AppIcon v-if="automation === null" name="u-plus" />
      <template v-if="automation">
        <span class="row-name">{{ automation.name || automation.path }}</span>
        <span class="secondary">
          {{ automation.enabled ? t("automations.steps_count", { count: automation.actions.length }) : t("automations.off") }}
        </span>
        <span v-if="problems.length > 0" class="secondary fold-problems">
          {{ t("editor.problems_count", { count: problems.length }) }}
        </span>
      </template>
      <span v-else>{{ t("automations.new") }}</span>
    </summary>
    <div class="form form-wide">
      <form class="form form-wide" @submit.prevent="submit" @input="fresh = false">
        <IssueList v-if="otherProblems.length > 0" :issues="otherProblems" />
        <label class="form-field">
          <span>{{ t("values.name") }}</span>
          <input v-model="draft.name" class="field" type="text" autocomplete="off" :disabled="!session.online">
          <span v-if="automation && !named">{{ t("values.name_needed") }}</span>
        </label>
        <ToggleField v-model="draft.enabled" :label="t('automations.enabled')" :disabled="!session.online" />

        <fieldset class="argument">
          <legend>{{ t("automations.when") }}</legend>
          <p v-if="starters.length === 0 && strayStarters.length === 0" class="secondary">{{ t("automations.when_none") }}</p>
          <p v-else class="secondary">{{ t("automations.when_hint") }}</p>
          <label v-for="each in starters" :key="each.id" class="check">
            <input v-model="draft.when" type="checkbox" :value="each.id" :disabled="!session.online">
            <span>{{ each.name }}</span>
            <span class="secondary">{{ each.kind }}</span>
          </label>
          <label v-for="id in strayStarters" :key="id" class="check">
            <input v-model="draft.when" type="checkbox" :value="id" :disabled="!session.online">
            <span>{{ t("automations.reference_unknown") }}</span>
          </label>
          <p v-if="draft.when.length === 0 && starters.length > 0" class="secondary">{{ t("automations.when_needed") }}</p>
        </fieldset>

        <fieldset v-if="schedules.length > 0 || strayWindows.length > 0" :aria-labelledby="duringName" class="argument">
          <legend><span :id="duringName">{{ t("automations.during") }}</span><InfoHint :about="t('automations.during')" :text="t('automations.during_hint')" /></legend>
          <label v-for="each in schedules" :key="each.id" class="check">
            <input v-model="draft.during" type="checkbox" :value="each.id" :disabled="!session.online">
            <span>{{ each.name || each.path }}</span>
          </label>
          <label v-for="id in strayWindows" :key="id" class="check">
            <input v-model="draft.during" type="checkbox" :value="id" :disabled="!session.online">
            <span>{{ t("automations.reference_unknown") }}</span>
          </label>
        </fieldset>

        <div class="form-field">
          <span><label :for="conditionField">{{ t("automations.condition") }}</label><InfoHint :about="t('automations.condition')" :text="t('automations.condition_hint')" /></span>
          <textarea
            :id="conditionField"
            v-model="draft.condition" class="field field-long field-code-text" autocapitalize="off" autocomplete="off"
            spellcheck="false" :disabled="!session.online"
          ></textarea>
        </div>
        <div v-if="names.length > 0" class="chips" role="group" :aria-label="t('automations.names')">
          <span class="secondary">{{ t("automations.names") }}</span>
          <button
            v-for="each in names" :key="each.name" class="chip" type="button" :disabled="!session.online"
            @click="addName(each.name)"
          >
            {{ each.name }}
          </button>
        </div>
        <IssueList v-if="conditionProblems.length > 0" :issues="conditionProblems" />

        <h4>{{ t("automations.actions") }}</h4>
        <fieldset v-for="(action, index) in draft.actions" :key="action.key" class="argument">
          <legend>{{ t("automations.step_number", { number: index + 1 }) }}</legend>
          <ActionFields
            v-model="draft.actions[index]!" :sequences="sequences" :names="names" :disabled="!session.online"
          />
          <p v-if="!isActionComplete(action)" class="secondary">{{ t("automations.step_incomplete") }}</p>
          <div class="confirm-actions">
            <button
              class="button" type="button" :disabled="!session.online || index === 0"
              :aria-label="t('automations.move_up', { number: index + 1 })" @click="draft.actions = moved(draft.actions, index, -1)"
            >
              {{ t("automations.up") }}
            </button>
            <button
              class="button" type="button" :disabled="!session.online || index === draft.actions.length - 1"
              :aria-label="t('automations.move_down', { number: index + 1 })" @click="draft.actions = moved(draft.actions, index, 1)"
            >
              {{ t("automations.down") }}
            </button>
            <button
              class="button" type="button" :disabled="!session.online || draft.actions.length === 1"
              :aria-label="t('automations.remove_step', { number: index + 1 })" @click="draft.actions.splice(index, 1)"
            >
              {{ t("automations.remove") }}
            </button>
          </div>
        </fieldset>
        <button class="button" type="button" :disabled="!session.online" @click="draft.actions.push(newAction())">
          {{ t("automations.add_step") }}
        </button>

        <button
          class="button" type="submit" :disabled="!able"
          :aria-label="automation ? t('editor.save_of', { name: automation.name }) : undefined"
        >
          <template v-if="automation">{{ working ? t("editor.saving") : t("editor.save") }}</template>
          <template v-else>{{ working ? t("files.creating") : t("files.create") }}</template>
        </button>
        <SaveOutcome :saved="automation ? saved && complete && operation === null : fresh" :outcome="outcome" />
      </form>
      <MoveTo
        v-if="automation" :path="automation.path" :name="automation.name || automation.path" :project="project"
        :change="change"
      />
      <DeleteAsk
        v-if="automation" :name="automation.name || automation.path" :operation="deleteOperation(automation.id)"
        :users="users" :used="t('files.delete_used')" :change="change" :busy="working"
      />
    </div>
  </details>
</template>
