import '@testing-library/jest-dom/vitest'

// jsdom has no layout, which Radix's slider asks about.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
}

// Nor anything to draw on. Genie's smoke is only for show.
HTMLCanvasElement.prototype.getContext = () => null
