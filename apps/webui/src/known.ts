// The boards and the drivers the board knows (docs/specs/projects-on-the-board.md): what
// it checks its projects against, and so what a screen offers. They come with the version
// of Primum the board has, so they are asked for once and kept while the page lives.

import { ref } from "vue";

import { api, ApiError } from "@/api/client";
import type { KnownHardware } from "@/api/types";
import { problemOfAsking } from "@/problem";
import { forgotten } from "@/session";

export const known = ref<KnownHardware | null>(null);
let asking: Promise<void> | null = null;

async function ask(): Promise<void> {
  try {
    known.value = await api.hardware();
  } catch (failure) {
    if (failure instanceof ApiError && failure.unpaired) {
      await forgotten(false);
      return;
    }
    // A board that does not answer, or answers an error, leaves them unknown: the screens
    // show the hardware as the project writes it, what is wrong with the board is said by
    // the screen that asks it for the project, and they are asked for again the next time
    // a screen needs them. Anything else is a bug of ours, which this raises.
    problemOfAsking(failure);
  } finally {
    asking = null;
  }
}

/** Ask the board for them, unless they are known or being asked for already. */
export function askKnown(): Promise<void> {
  if (known.value !== null) return Promise.resolve();
  asking ??= ask();
  return asking;
}
