<script setup lang="ts">
import { computed, defineComponent, h, watch, type Component, type PropType } from "vue";
import { RouterView, useRoute, type RouteLocationNormalizedLoaded } from "vue-router";

import { api } from "@/api/client";
import AlertStrip from "@/components/AlertStrip.vue";
import AppIcon from "@/components/AppIcon.vue";
import BoardsPanel from "@/components/BoardsPanel.vue";
import ProjectsTree from "@/components/ProjectsTree.vue";
import ProjectTabs from "@/components/ProjectTabs.vue";
import TabBar from "@/components/TabBar.vue";
import WorkPanel from "@/components/WorkPanel.vue";
import { opened } from "@/board";
import { t } from "@/i18n";
import { openProjects, visited } from "@/openProjects";
import { itemOf, partOf, type Part } from "@/parts";
import { command } from "@/session";
import { studioShell } from "@/studio";
import ProjectView from "@/views/ProjectView.vue";

const route = useRoute();
// A device that is not paired sees nothing of the board: only where to give its code.
const paired = computed(() => route.name !== undefined && route.name !== "pair");
// In Primum Studio the page is laid out for a desk (decision 0062): the screens' names
// and the panic button in the bar, the boards and the projects of the one shown beside
// the screens. In a browser, on a phone, nothing of it is there.
const shell = studioShell();
if (shell !== null) document.documentElement.classList.add("studio");
// Which board the screens are of is always in sight: an order goes to that one.
const board = opened();

// In Studio a project that is looked at stays open, in a tab, until it is closed (decision
// 0063): it is kept as it was left, with what was typed in it. Each open project is kept
// under a name of its own, which is how a kept screen is let go when its tab is closed.
const keptName = (id: string): string => `project-${id}`;
const kept = computed(() => openProjects.map((open) => keptName(open.id)));
const views = new Map<string, Component>();

function viewOf(id: string): Component {
  const made =
    views.get(id) ??
    defineComponent({
      name: keptName(id),
      props: {
        part: { type: String as PropType<Part>, default: "summary" },
        item: { type: String as PropType<string | null>, default: null },
      },
      setup: (props) => () => h(ProjectView, { id, part: props.part, item: props.item }),
    });
  views.set(id, made);
  return made;
}

const projectOf = (at: RouteLocationNormalizedLoaded): string | null =>
  at.name === "project" && typeof at.params.id === "string" ? at.params.id : null;
// The screen an address shows: a project is its kept screen, told its part; any other is
// the screen of the address, told nothing.
function shownAt(at: RouteLocationNormalizedLoaded, screen: Component): Component {
  const id = projectOf(at);
  return id === null ? screen : viewOf(id);
}
const propsOf = (at: RouteLocationNormalizedLoaded) =>
  projectOf(at) === null ? {} : { part: partOf(at.params.part), item: itemOf(at.params.item) };

if (shell !== null) {
  // Before the screen is drawn: a project is open by the time its screen is asked for.
  watch(
    () => route.fullPath,
    (at) => {
      const id = projectOf(route);
      if (id !== null) visited(id, at);
    },
    { immediate: true, flush: "sync" },
  );
  // A tab that was closed takes its kept screen with it; opened again, it starts anew.
  watch(kept, (names) => {
    for (const id of [...views.keys()]) if (!names.includes(keptName(id))) views.delete(id);
  });
}

// Never disabled, as on the Control screen: a button that might not answer is no panic button.
const panic = () => command(api.panic());
</script>

<template>
  <header class="bar">
    <AppIcon name="primum-mark-mono" class="icon-logo" />
    <h1 class="logotype">{{ t("app.title") }}</h1>
    <TabBar v-if="shell !== null && paired" />
    <p v-if="shell !== null" class="bar-board">
      {{ t("boards.shown", { name: board?.name ?? t("boards.local") }) }}
      <span v-if="board" class="secondary board-address">{{ board.address }}</span>
    </p>
    <button
      v-if="shell !== null && paired" class="panic bar-panic" type="button"
      aria-describedby="bar-panic-description" :title="t('panic.description')" @click="panic"
    >
      <AppIcon name="i-panic" />
      <span>{{ t("panic.button") }}</span>
    </button>
    <!-- What the button does, for who does not see the bubble a pointer brings. -->
    <p v-if="shell !== null && paired" id="bar-panic-description" class="unseen">{{ t("panic.description") }}</p>
  </header>
  <div class="frame" :class="{ workbench: shell !== null }">
    <aside v-if="shell !== null && paired" class="workbench-side">
      <BoardsPanel :shell="shell" />
      <ProjectsTree />
    </aside>
    <div class="work">
      <ProjectTabs v-if="shell !== null && paired" />
      <main>
        <AlertStrip v-if="paired" />
        <RouterView v-if="shell !== null" v-slot="{ Component: screen, route: at }">
          <KeepAlive v-if="screen" :include="kept">
            <component :is="shownAt(at, screen)" :key="projectOf(at) ?? at.name" v-bind="propsOf(at)" />
          </KeepAlive>
        </RouterView>
        <RouterView v-else />
      </main>
      <WorkPanel v-if="shell !== null && paired" />
    </div>
  </div>
  <TabBar v-if="shell === null && paired" />
</template>
