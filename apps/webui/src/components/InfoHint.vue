<script setup lang="ts">
// What explains a field or a section, kept out of the way: an icon next to its name that
// shows the text in a bubble over what is below, when it is pressed (a finger, a mouse,
// or Enter or Space on it once the keyboard is there) or a mouse points at it. Only for
// what is always true of the thing: a warning, a problem or what a change will do is said
// in sight, not here.
import { computed, onBeforeUnmount, ref, useId, watch } from "vue";

import AppIcon from "@/components/AppIcon.vue";
import { t } from "@/i18n";

// `about` is the name of what it explains, for whoever does not see the icon. Whoever
// uses this puts it next to that name, not inside what names a field or a section: in a
// heading its text would be part of the name of the section, and in a label the label
// would be the icon's (a button takes a label before the field after it does), so a press
// on the name would open this and not reach the field.
defineProps<{ text: string; about: string }>();

const MOUSE = "mouse";

const id = useId();
const root = ref<HTMLElement | null>(null);
// Pressed open, it stays until it is pressed again, something else is, or Escape; pointed
// at, it is there while the pointer is.
const pressed = ref(false);
const pointed = ref(false);
const open = computed(() => pressed.value || pointed.value);

// Only a mouse points: a finger that touches is a press, and nothing says when it has
// left, so a bubble it had "pointed at" would stay after the press that closes it. The
// mouse events a browser makes up after a touch are not listened to for the same reason.
function point(event: PointerEvent, at: boolean): void {
  if (event.pointerType === MOUSE) pointed.value = at;
}

function close(): void {
  pressed.value = false;
  pointed.value = false;
}

function pressedElsewhere(event: Event): void {
  if (event.target instanceof Node && root.value?.contains(event.target)) return;
  close();
}

watch(open, (shown) => {
  if (shown) document.addEventListener("pointerdown", pressedElsewhere);
  else document.removeEventListener("pointerdown", pressedElsewhere);
});
onBeforeUnmount(() => document.removeEventListener("pointerdown", pressedElsewhere));
</script>

<template>
  <span ref="root" class="info" @pointerenter="point($event, true)" @pointerleave="point($event, false)" @keydown.esc="close">
    <button
      class="info-button" type="button" :aria-label="t('info.about', { name: about })" :aria-expanded="open" :aria-controls="id"
      @click="pressed = !pressed" @blur="close"
    >
      <AppIcon name="s-info" />
    </button>
    <!-- Always there, and empty until it is open: what is put in it is read out to whoever
         does not see it, which a bubble that came with its text would not be. -->
    <span :id="id" class="info-said" aria-live="polite">
      <!-- A press on the bubble puts it away: it is over what the person may want next. -->
      <span v-if="open" class="info-bubble" @click="close">{{ text }}</span>
    </span>
  </span>
</template>
