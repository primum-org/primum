<script setup lang="ts">
// One project the board keeps, a part at a time (parts.ts): what it says of itself and its
// problems, its variables, its hardware, its sequences and its automations, changed with
// operations made on the revision this device saw. Above the parts, the folder whose things
// they show is chosen. A change the project refuses says why
// next to the form it came from; one made on a project that changed meanwhile is not made,
// and the project is read again. No change of the project changes what the board runs:
// that is asked for apart, in two steps (DeployPanel).
import { computed, provide, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { api, ApiError, projectArchive } from "@/api/client";
import type { ProjectBody } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import AutomationsPart from "@/components/AutomationsPart.vue";
import DeployPanel from "@/components/DeployPanel.vue";
import FolderChooser from "@/components/FolderChooser.vue";
import HardwarePart from "@/components/HardwarePart.vue";
import IssueList from "@/components/IssueList.vue";
import OtherFiles from "@/components/OtherFiles.vue";
import ProblemNotice from "@/components/ProblemNotice.vue";
import ProjectForm from "@/components/ProjectForm.vue";
import ProjectParts from "@/components/ProjectParts.vue";
import SequencesPart from "@/components/SequencesPart.vue";
import VariablesPart from "@/components/VariablesPart.vue";
import { filesOf, FOLDERS, folderOf, followed, foldersAbove, foldersOf, isWithin, ROOT, shownFolder } from "@/files";
import type { Operation } from "@/generated/formats";
import { t } from "@/i18n";
import { askKnown, known } from "@/known";
import type { Part } from "@/parts";
import { problemOfAsking, problemOfOrder, type Problem } from "@/problem";
import { errorsOf, manifestOf } from "@/project";
import type { Outcome } from "@/saving";
import { forgotten, session } from "@/session";
import { when } from "@/when";

const STALE = "project.revision_stale";

const props = withDefaults(defineProps<{ id: string; part?: Part; item?: string | null }>(), { part: "summary", item: null });

const project = ref<ProjectBody | null>(null);
const problem = ref<Problem | null>(null);
// How many times the project shown was replaced: an answer to a question asked before the
// last one says what the project was, and is dropped.
let replaced = 0;

function show(answer: ProjectBody): void {
  project.value = answer;
  replaced += 1;
}

// The sequence that is open in Sequences. It stays open, with what is being typed in it,
// while another part is looked at: only an address in Sequences says another, or none.
const sequence = ref<string | null>(null);
watch(
  [() => props.part, () => props.item],
  ([part, item]) => {
    if (part === "sequences") sequence.value = item;
  },
  { immediate: true },
);

// The folder asked for, and the ones made here that have nothing in them yet: a project
// has no folders of its own, so one is only a place to put things until a file is in it.
const chosen = ref(ROOT);
const added = ref<string[]>([]);
const files = computed(() => (project.value === null ? [] : filesOf(project.value)));
// The folders above a new one are folders too, even once their last file is elsewhere: the
// tree draws them, so they are ones to choose.
const pending = computed(() => added.value.flatMap((each) => [each, ...foldersAbove(each)]).filter((each) => each !== ROOT));
const folders = computed(() => [...new Set([...foldersOf(files.value), ...pending.value])]);
// The folder asked for while it is there; the nearest above it once it is gone.
const folder = computed(() => shownFolder(folders.value, chosen.value));
provide(FOLDERS, folders);

function addFolder(path: string): void {
  if (!folders.value.includes(path)) added.value = [...added.value, path];
}

// The new folders inside it are forgotten with it: one left would keep it in the tree.
function dropFolder(path: string): void {
  added.value = added.value.filter((each) => !isWithin(each, path));
}

// A folder that was moved takes along whoever was looking at it, or inside it, and the new
// folders inside it that the board knows nothing of.
function folderMoved(from: string, to: string): void {
  chosen.value = followed(chosen.value, from, to);
  added.value = added.value.map((each) => followed(each, from, to));
}

// A file taken out of the folder that is shown is followed to where it went: what was
// moved stays in sight, in its form, and the folder above the parts says where it is now.
function followMoved(operation: Operation, before: ProjectBody): void {
  if (operation.op !== "move_file" || operation.path === undefined) return;
  const was = filesOf(before).find((each) => each.id === operation.file);
  if (was !== undefined && was.folder === folder.value) chosen.value = folderOf(operation.path);
}

function forget(): void {
  chosen.value = ROOT;
  added.value = [];
  sequence.value = props.part === "sequences" ? props.item : null;
  project.value = null;
  problem.value = null;
  replaced += 1;
}

async function load(): Promise<void> {
  const asked = replaced;
  try {
    const answer = await api.project(props.id);
    if (asked === replaced) show(answer);
    problem.value = null;
  } catch (failure) {
    if (failure instanceof ApiError && failure.unpaired) {
      await forgotten(false);
      return;
    }
    // Out of reach is said above every screen already, and the project is asked for again
    // when the board is back.
    const asking = problemOfAsking(failure);
    problem.value = asking === "offline" ? null : asking;
  }
}

// Asked for when the board is there, when it is back, and whenever the board says its
// projects changed: its count starts over with the service, so any other number is news.
// Each is watched by itself: a state that says the same of the projects (a beat, a
// variable, several a second during a show) asks for nothing.
watch(
  [() => session.online, () => session.state?.projects, () => props.id],
  ([online, , id], [, , before]) => {
    // Another project was asked for: the one shown goes at once, so that nothing typed
    // over it is saved on the other while the board answers.
    if (before !== undefined && id !== before) forget();
    if (online) void load();
  },
  { immediate: true },
);

// What the board knows of boards and drivers is asked for when a part that shows it is
// opened (the hardware, the sequences for the actions of each element, and the
// automations for which elements are inputs), and again
// when the board is back if it had not answered.
watch(
  [() => props.part, () => session.online],
  ([part, online]) => {
    if ((part === "hardware" || part === "sequences" || part === "automations") && online) void askKnown();
  },
  { immediate: true },
);

// The changes asked for are made one at a time, each on the revision the one before left:
// two forms saved at once (a file while a folder is being moved) would both name the same
// revision, and the second would be told another device changed the project.
let last: Promise<unknown> = Promise.resolve();

function change(operation: Operation): Promise<Outcome> {
  const made = last.then(() => apply(operation));
  // One that fails for a reason of ours is raised to whoever asked, and holds up none.
  last = made.catch(() => undefined);
  return made;
}

async function apply(operation: Operation): Promise<Outcome> {
  if (project.value === null) return { problem: null, issues: [] };
  const asked = props.id;
  try {
    const before = project.value;
    const answer = await api.operate(asked, before.revision, operation);
    // Another project was opened meanwhile: the answer is of the one that was left.
    if (asked === props.id) {
      followMoved(operation, before);
      show(answer);
    }
    return { problem: null, issues: [] };
  } catch (failure) {
    if (failure instanceof ApiError && failure.unpaired) {
      await forgotten();
      return { problem: "forgotten", issues: [] };
    }
    const refused = failure instanceof ApiError ? failure.issues : [];
    // Another device changed the project, or nobody knows whether this change was made:
    // either way what is shown may be old.
    if (!(failure instanceof ApiError) || failure.code === STALE) void load();
    return { problem: problemOfOrder(failure), issues: refused };
  }
}

const manifest = computed(() => (project.value === null ? null : manifestOf(project.value)));
const errors = computed(() => (project.value === null ? 0 : errorsOf(project.value)));
const name = computed(() => project.value?.name ?? t("projects.unnamed"));
</script>

<template>
  <RouterLink class="link" :to="{ name: 'projects' }">
    <AppIcon name="u-back" />
    <span>{{ t("editor.back") }}</span>
  </RouterLink>
  <ProblemNotice v-if="problem" :problem="problem" />
  <p v-else-if="project === null" class="secondary">{{ t("editor.unknown") }}</p>

  <template v-if="project">
    <h2 id="project-name" class="title">{{ name }}</h2>
    <FolderChooser
      :files="files" :folders="folders" :folder="folder" :change="change" @choose="chosen = $event"
      @add="addFolder" @drop="dropFolder" @moved="folderMoved"
    />
    <ProjectParts :id="id" :current="part" :sequence="sequence" />

    <!-- Every part is there, and the others are out of sight: what is typed in one is
         still there after a look at another. -->
    <div v-show="part === 'summary'" class="part-shown">
      <div class="panel">
        <p v-if="project.changedAt" class="secondary">
          {{ t("projects.changed", { when: when(project.changedAt) }) }}
        </p>
        <p v-if="project.valid" class="stated">
          <AppIcon name="s-ok" />
          <span>{{ t("editor.valid") }}</span>
        </p>
        <p v-else class="notice notice-warning">
          <AppIcon name="s-warn" />
          <span class="notice-text">{{ t("editor.invalid", { count: errors }) }}</span>
        </p>
        <p class="secondary">{{ t("editor.not_running") }}</p>
        <a class="button" :href="projectArchive(project.id)" download>
          {{ t("editor.download") }}
        </a>
      </div>

      <!-- Not kept out of sight as the parts are: it holds nothing typed, and it asks the
           board for its packages while it is there. -->
      <DeployPanel v-if="part === 'summary'" :project="project" @stale="load" />

      <section class="list" aria-labelledby="project-heading">
        <h2 id="project-heading">{{ t("editor.project") }}</h2>
        <ProjectForm v-if="manifest" :manifest="manifest" :change="change" />
        <p v-else class="secondary">{{ t("editor.manifest_unreadable") }}</p>
      </section>

      <section v-if="project.problems.length > 0" class="list" aria-labelledby="problems-heading">
        <h2 id="problems-heading">{{ t("editor.problems") }}</h2>
        <IssueList :issues="project.problems" places />
      </section>

      <OtherFiles :project="project" />
    </div>

    <VariablesPart
      v-show="part === 'variables'" :project="project" :folder="folder" :change="change" @choose="chosen = $event"
    />

    <HardwarePart v-show="part === 'hardware'" :project="project" :known="known" :folder="folder" :change="change" />

    <SequencesPart
      v-show="part === 'sequences'" :project="project" :known="known" :folder="folder" :item="sequence"
      :change="change"
    />

    <AutomationsPart
      v-show="part === 'automations'" :project="project" :known="known" :folder="folder" :change="change"
    />
  </template>
</template>
