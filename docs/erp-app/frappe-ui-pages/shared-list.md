# The shared list (a list that loads more as the user scrolls)

One list is used by both builds: `hub_erp/public/js/virtual_list/VirtualList.vue`. It is under `public/js` and not in `frontend/` because
the Desk bundles (the Item Explorer and Contractor Explorer grids, the tree picker's list) and the UI-kit pages (the Done tab of Field Service, the Purchase Orders and Purchase Invoices pages of a contractor user, the Machines and History cards of the Customer summary) all use it, and
the framework's Vue only reaches code under `public/js`. The UI-kit build imports it through `src/shared/virtual_list.js`; `build.mjs`
and `vitest.config.js` make it use this package's Vue and `@tanstack/vue-virtual` (`resolve.dedupe`), which `package.json` lists for that.
The component uses nothing of Desk or UI-kit.

It draws only the rows on screen (TanStack Virtual), emits `more` before the user reaches the end (`virtual_list/paging.js`: when the drawn
rows are within 20 of the last loaded row; after a failed call, only when the user scrolls again), keeps one extra row at the end while there
is a next page (the loading row), and shows the `empty` slot when there are no rows and no call is on its way. The caller keeps its markup, its
data and its server call.

To make a new list:

1. Hold the rows loaded so far in an array and the three states: `hasMore` (there is a next page), `busy` (a call is on its way) and `failed`
   (the last call for the next page failed). TanStack Query's `useInfiniteQuery` gives them as `hasNextPage`, `isFetching` and
   `isFetchNextPageError`; a plain list sets them itself.
2. Use `<VirtualList :items :item-key :row-height :has-more :busy :failed @more="loadNextPage">`. The default slot gets `rows`
   (`{key, index, start, size, item}`: `item` is the row's data, or `null` for the loading row, which you draw as you like) and `totalSize`.
   Draw a wrapper of `totalSize` pixels high and each row in it at `translateY(row.start)`.
3. `scroll="self"` (the default) when the list is a box of its own: give it a height and `overflow: auto`, as `.pe-scroll` does.
   `scroll="ancestor"` when the list is part of a page, such as a page in a UI-kit shell: the nearest element above it that scrolls up and
   down scrolls. `scroll="window"` when the list is part of a web page that scrolls as a whole (the shop's product list): the browser window
   scrolls (TanStack's window virtualizer), and the list reads where it starts in the page. A list does not change its mode after it is made.
4. Rows of different heights: a guess in `row-height`, and `:ref="measure"` with `:data-index="row.index"` on each row's element
   (the slot gives `measure`); `gap` is the space between two rows.
5. Test it with a size given to the scroll box: jsdom lays nothing out (`frontend/src/desk/virtual_list.test.js` shows how; for `scroll="window"` it gives
   `window.innerHeight` and moves `window.scrollY`).

The list also tells the caller which row is at the top of the screen (`top`, for example to write the place in the page address) and takes a
`lookahead`, the number of rows before the last loaded row at which it asks for the next page (20 by default; a list of tall rows, like the shop's cards, asks for fewer).

`Field Service`'s Done tab (`JobList.vue`) and the Purchase Orders and Purchase Invoices pages (`PagedRows.vue`) are the example of a page list and the Item Explorer (`ItemExplorer.vue`) of a grid.
