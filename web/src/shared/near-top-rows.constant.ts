/**
 * How close to the top a row has to render before the page before it is worth fetching.
 *
 * Not 0: overscan already draws a few rows past what the reader can see, and waiting for the
 * very first row to mount would fetch one screen later than a reader scrolling up expects.
 */
export const NEAR_TOP_ROWS = 5;
