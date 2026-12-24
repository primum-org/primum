<script setup lang="ts">
// What the board did and why, and how its automations and schedules stand: the state says
// how things are, the trace how they got there. Nothing here is changed: editing
// automations and schedules is the editor's (block 5.7).
import { computed } from "vue";

import AppIcon from "@/components/AppIcon.vue";
import TraceList from "@/components/TraceList.vue";
import { catalog, t } from "@/i18n";
import { session } from "@/session";

// The ones that failed first: what a person comes here to find.
const automations = computed(() =>
  [...(session.state?.automations ?? [])].sort((one, other) => Number(other.problem !== null) - Number(one.problem !== null)),
);
const schedules = computed(() => session.state?.schedules ?? []);

const problemText = (problem: NonNullable<(typeof automations.value)[number]["problem"]>): string =>
  catalog().error(problem).message;

function scheduleWord(open: boolean | null): string {
  if (open === null) return t("schedule.time_unknown");
  return open ? t("schedule.open") : t("schedule.closed");
}
</script>

<template>
  <section v-if="automations.length > 0" class="list" aria-labelledby="automations-heading">
    <h2 id="automations-heading">{{ t("activity.automations") }}</h2>
    <ul>
      <li v-for="automation in automations" :key="automation.id" class="row">
        <AppIcon name="u-rule" />
        <span class="row-name">{{ automation.name }}</span>
        <span class="row-state secondary">
          {{ automation.enabled ? t("automation.enabled") : t("automation.disabled") }}
        </span>
        <p v-if="automation.problem" class="row-note row-problem">
          <AppIcon name="s-warn" />
          <span>{{ problemText(automation.problem) }}</span>
        </p>
      </li>
    </ul>
  </section>

  <section v-if="schedules.length > 0" class="list" aria-labelledby="schedules-heading">
    <h2 id="schedules-heading">{{ t("activity.schedules") }}</h2>
    <ul>
      <li v-for="schedule in schedules" :key="schedule.id" class="row">
        <AppIcon name="u-clock" />
        <span class="row-name">{{ schedule.name }}</span>
        <span class="row-state" :class="{ active: schedule.open === true }">{{ scheduleWord(schedule.open) }}</span>
      </li>
    </ul>
  </section>

  <section class="list" aria-labelledby="trace-heading">
    <h2 id="trace-heading">{{ t("activity.trace") }}</h2>
    <TraceList />
  </section>
</template>
