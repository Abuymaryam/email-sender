import { useState } from "react";
import { createRoot } from "react-dom/client";
import { api, setPassword } from "./api";
import { Dashboard, Senders, Templates, NewCampaign, Logs } from "./pages";
import "./style.css";

const pages = { Dashboard, "Sender accounts": Senders, "Email templates": Templates, "New campaign": NewCampaign, "Email logs": Logs };

function App() {
  const [ok, setOk] = useState(false), [error, setError] = useState("");
  const [page, setPage] = useState<keyof typeof pages>("Dashboard");
  const Page = pages[page];
  if (!ok) return <form className="mx-auto mt-24 grid max-w-xs gap-3 p-4" onSubmit={e => {
    e.preventDefault(); setPassword(String(new FormData(e.currentTarget).get("p")));
    api("/stats").then(() => setOk(true)).catch(x => setError(x.message));
  }}><h1 className="text-2xl font-bold">Email Sender</h1><input name="p" type="password" placeholder="Admin password" required />
    <button>Log in</button><p role="alert">{error}</p></form>;
  return <div className="min-h-screen md:flex">
    <nav className="flex flex-wrap gap-1 border-b-4 border-[#c8975a] bg-[#17302f] p-3 md:w-52 md:flex-col md:border-b-0 md:border-r-4">
      {(Object.keys(pages) as (keyof typeof pages)[]).map(p => <button key={p} aria-current={p === page}
        className={p === page ? "!bg-[#c8975a] !text-black text-left" : "text-left"} onClick={() => setPage(p)}>{p}</button>)}
    </nav>
    <main className="min-w-0 flex-1 p-4"><h1 className="mb-3 text-2xl font-bold">{page}</h1><Page /></main>
  </div>;
}
createRoot(document.getElementById("root")!).render(<App />);
