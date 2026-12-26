import React from "react";
import ReactDOM from "react-dom/client";

import App from "@/App";
import { FilterProvider } from "@/context/FilterContext";
import { ToastProvider } from "@/context/ToastContext";
import "@/index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ToastProvider>
      <FilterProvider>
        <App />
      </FilterProvider>
    </ToastProvider>
  </React.StrictMode>
);
