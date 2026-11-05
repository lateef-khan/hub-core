import autoprefixer from "autoprefixer";
import tailwindcss from "tailwindcss";

import scopeToPage from "./scope-to-page.js";

export default { plugins: [tailwindcss, scopeToPage(), autoprefixer] };
