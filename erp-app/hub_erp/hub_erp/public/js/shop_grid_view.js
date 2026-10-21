// License: MIT
// The shop opens its product list as a grid. Webshop reads the view from the browser's localStorage and
// shows a list when nothing is stored (webshop/www/all-products/index.js:8). A visitor who has picked a view
// keeps it.
if (!localStorage.getItem("product_view")) {
	localStorage.setItem("product_view", "Grid View");
}
