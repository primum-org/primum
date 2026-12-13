<script setup lang="ts">
// The automations of the folder that is chosen and what they are made with: the
// automations, the events that start them and the schedules, each a list of forms that
// ends with the one that makes a new one there. Each is a file of its own, named by its id;
// a file whose id cannot be read is listed with the project's other files. An automation
// names events, schedules and sequences of any folder.
import { computed } from "vue";
import { RouterLink } from "vue-router";

import type { IssueBody, KnownHardware, ProjectBody } from "@/api/types";
import { automationsOf, eventsOf, schedulesOf } from "@/automations";
import AppIcon from "@/components/AppIcon.vue";
import AutomationForm from "@/components/AutomationForm.vue";
import EventForm from "@/components/EventForm.vue";
import InfoHint from "@/components/InfoHint.vue";
import NamedFileCreate from "@/components/NamedFileCreate.vue";
import ScheduleForm from "@/components/ScheduleForm.vue";
import { folderOf } from "@/files";
import { t } from "@/i18n";
import { manifestOf } from "@/project";
import type { Change } from "@/saving";
import { sequencesOf } from "@/sequences";

const props = defineProps<{ project: ProjectBody; known: KnownHardware | null; folder: string; change: Change }>();

const automations = computed(() => automationsOf(props.project));
const events = computed(() => eventsOf(props.project));
const schedules = computed(() => schedulesOf(props.project));
const sequences = computed(() => sequencesOf(props.project));
// Without a time zone the board cannot tell when a time of a schedule is.
const here = <T extends { path: string }>(all: readonly T[]): T[] => all.filter((each) => folderOf(each.path) === props.folder);
const shownAutomations = computed(() => here(automations.value));
const shownEvents = computed(() => here(events.value));
const shownSchedules = computed(() => here(schedules.value));
const noTimeZone = computed(() => schedules.value.length > 0 && manifestOf(props.project)?.timeZone === "");

const problemsIn = (path: string): IssueBody[] => props.project.problems.filter((issue) => issue.path === path);

// A form is of its file, wherever the file is moved to: two files with one id (a copy
// made by hand) are told apart by their path.
function keyOf(all: readonly { id: string; path: string }[], one: { id: string; path: string }): string {
  const twin = all.some((other) => other.id === one.id && other.path !== one.path);
  return twin ? one.id + one.path : one.id;
}
</script>

<template>
  <div class="part-shown">
    <section class="list" aria-labelledby="automations-part-heading">
      <div class="headed">
        <h2 id="automations-part-heading">{{ t("editor.part_automations") }}</h2>
        <InfoHint :about="t('editor.part_automations')" :text="t('automations.about')" />
      </div>
      <p v-if="shownAutomations.length === 0" class="secondary">{{ t("automations.none") }}</p>
      <div class="folds">
        <AutomationForm
          v-for="automation in shownAutomations" :key="keyOf(automations, automation)" :automation="automation" :folder="folder"
          :project="project" :events="events" :schedules="schedules" :sequences="sequences"
          :problems="problemsIn(automation.path)" :change="change"
        />
        <AutomationForm
          :key="`new in ${folder}`" :automation="null" :folder="folder" :project="project" :events="events" :schedules="schedules" :sequences="sequences"
          :problems="[]" :change="change"
        />
      </div>
    </section>

    <section class="list" aria-labelledby="events-part-heading">
      <div class="headed">
        <h2 id="events-part-heading">{{ t("events.heading") }}</h2>
        <InfoHint :about="t('events.heading')" :text="t('automations.events_about')" />
      </div>
      <p v-if="shownEvents.length === 0" class="secondary">{{ t("automations.events_none") }}</p>
      <div class="folds">
        <EventForm
          v-for="event in shownEvents" :key="keyOf(events, event)" :event="event" :project="project" :known="known"
          :problems="problemsIn(event.path)" :change="change"
        />
        <NamedFileCreate :key="folder" kind="event" :folder="folder" :change="change" />
      </div>
    </section>

    <section class="list" aria-labelledby="schedules-part-heading">
      <div class="headed">
        <h2 id="schedules-part-heading">{{ t("activity.schedules") }}</h2>
        <InfoHint :about="t('activity.schedules')" :text="t('automations.schedules_about')" />
      </div>
      <template v-if="noTimeZone">
        <p class="notice notice-warning" role="status">
          <AppIcon name="s-warn" />
          <span class="notice-text">{{ t("automations.no_time_zone") }}</span>
        </p>
        <RouterLink class="link" :to="{ name: 'project', params: { id: project.id, part: '', item: '' } }">
          {{ t("automations.to_summary") }}
        </RouterLink>
      </template>
      <p v-if="shownSchedules.length === 0" class="secondary">{{ t("automations.schedules_none") }}</p>
      <div class="folds">
        <ScheduleForm
          v-for="schedule in shownSchedules" :key="keyOf(schedules, schedule)" :schedule="schedule" :project="project"
          :problems="problemsIn(schedule.path)" :change="change"
        />
        <NamedFileCreate :key="folder" kind="schedule" :folder="folder" :change="change" />
      </div>
    </section>
  </div>
</template>
