import { useContext } from "react";
import { ThemeContext } from "../context/theme-state";
export function useTheme() {
  return useContext(ThemeContext);
}
