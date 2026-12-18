const pending = new WeakMap();
export function showScrollbar(element) {
  if (!pending.has(element)) element.dataset.t3Scrolling = '';
  clearTimeout(pending.get(element));
  pending.set(element, setTimeout(() => {
    delete element.dataset.t3Scrolling;
    pending.delete(element);
  }, 600));
}

// Scroll events don't bubble or cross shadow roots.
export function onViewportScroll({ target }) {
  showScrollbar(target.scrollingElement || target);
}
