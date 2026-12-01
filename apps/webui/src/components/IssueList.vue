<script setup lang="ts">
// The problems of a project, or the ones that refused a change, as a person reads them:
// what each says, what to do, and, when asked for, the file it is in. An error and a
// warning are told apart by a word, not by a color alone.
import type { IssueBody } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import { catalog, t } from "@/i18n";

defineProps<{ issues: readonly IssueBody[]; places?: boolean }>();

const textOf = (issue: IssueBody) => catalog().error(issue);
const isError = (issue: IssueBody): boolean => issue.severity === "error";
</script>

<template>
  <ul class="issues">
    <li
      v-for="(issue, index) in issues" :key="index" class="issue"
      :class="isError(issue) ? 'issue-error' : 'issue-warning'"
    >
      <AppIcon name="s-warn" />
      <div class="notice-text">
        <p>
          <strong>{{ isError(issue) ? t("issues.error") : t("issues.warning") }}</strong>
          {{ textOf(issue).message }}
        </p>
        <p v-if="textOf(issue).hint" class="secondary">{{ textOf(issue).hint }}</p>
        <p v-if="places && issue.path" class="secondary issue-place">{{ issue.path }}</p>
      </div>
    </li>
  </ul>
</template>
