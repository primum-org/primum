// What a tab keeps is of one test: the next starts with nothing kept.
import { afterEach } from "vitest";

afterEach(() => {
  sessionStorage.clear();
});
