# The shop look (`shop/theme.py`)

The Website Theme **Hub Shop**: a white page, a frosted white header, black pill buttons, soft grey cards, a
quiet footer and pure black as the one accent. It is a theme, so it is data a company can change; it is not
a custom page. Nothing in it names a company, a logo or a colour of one.

- The SCSS is in `shop/theme/overrides.scss` (Bootstrap variables, compiled before Bootstrap) and
  `shop/theme/custom.scss` (the rules). Each install and migrate writes the two files into the theme record, and
  saves the theme (the framework compiles it on save) only when a file differs. Edit the files, not the record.
- The colours are four Color records (`Shop Black`, `Shop Ink`, `Shop Grey`, `Shop White`), made once. A
  company that wants another accent points the theme's Primary Color at its own Color record, or changes the
  record's value. This step never writes either back. The buttons, the checkboxes and the login page use
  `$primary`, so they follow. The login components of the framework version 16 reset `$primary` to its own near-black
  (`frappe/public/scss/espresso/_colors.scss:26`) after the theme's Primary Color is read, so `overrides.scss`
  keeps the Color's value in `$hub-primary` and `custom.scss` puts it back.
- Website Settings, "Website Theme" is set to Hub Shop only while it is empty or the framework's "Standard". A theme a
  person chose stays.
- No Google Font: the theme's Google Font field is empty, because it makes each visitor's browser call
  `fonts.googleapis.com`. The font stack is the system's, then the Inter that the framework bundles.
- Webshop's own stylesheet loads after the theme and reads the framework's CSS variables (`--gray-100`,
  `--card-border-radius`, `--text-muted`, ...); `custom.scss` sets those, so Webshop's markup is not changed.
  The login components of the framework version 16 (`es-button`, `es-input`) load after the theme, so their rules use `!important`.
  Add to Cart draws a black icon on a black button unless `--icon-stroke` is white, which `custom.scss` sets.
- The cart page fits a phone through `custom.scss` only. Webshop hides two of the Items table's four columns below
  992px, but its Net Total row still has five cells, so the table grew wider than the card and cut off the amounts.
  Below 992px the Net Total footer is a bottom caption that spans the full table width, with a flex row inside, so
  its amount lines up with the item amounts; below 576px each item stacks (item, then quantity and amount). Webshop's
  own rules start with `#page-cart` and the cell widths are inline styles, so these rules start with `#page-cart` and
  use `!important` on the width. There is no unit test for the CSS (it has no source of truth outside itself);
  the check is the phone screen in the release test.
- `public/js/shop_grid_view.js` (`web_include_js`) opens the product list as a grid: Webshop reads the view
  from the browser's `localStorage` and shows a list when nothing is stored
  (`webshop/www/all-products/index.js:8`). A visitor who picked a view keeps it.
