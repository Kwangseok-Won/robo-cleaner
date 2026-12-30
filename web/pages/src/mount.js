import { createRoot } from "react-dom/client";

// While developing, a changed module runs again. The page keeps its root then.
export function mount(selector, page) {
  const place = document.querySelector(selector);
  (place.root ??= createRoot(place)).render(page);
}
