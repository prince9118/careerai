export const THEME_KEY = "cp-theme";

/** Inlined in <head>: applies a saved dark choice before first paint, so it never flashes light. */
export const THEME_SCRIPT = `try{if(localStorage.getItem("${THEME_KEY}")==="dark")document.documentElement.classList.add("dark")}catch(e){}`;
