/** Nothing but a clock. A page behind another one gets its own timers late, and the worker that counts is busy while it counts: the sign of life must not wait for either. */
setInterval(() => (self as unknown as { postMessage: (tick: 0) => void }).postMessage(0), 250);
