import { useEffect, useState } from "react";

import Shell from "./layout/Shell.jsx";
import ComingSoon from "./pages/ComingSoon.jsx";
import Competitors from "./pages/Competitors.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Autopilot from "./pages/Autopilot.jsx";
import ImageStudio from "./pages/ImageStudio.jsx";
import ProjectEditor from "./pages/ProjectEditor.jsx";
import ScriptWriter from "./pages/ScriptWriter.jsx";
import Projects from "./pages/Projects.jsx";
import Publishing from "./pages/Publishing.jsx";
import Settings from "./pages/Settings.jsx";
import SoundLibrary from "./pages/SoundLibrary.jsx";
import VoiceLab from "./pages/VoiceLab.jsx";
import { useRoute } from "./router.js";

export default function App() {
  const route = useRoute();
  const [health, setHealth] = useState(null);
  const [offline, setOffline] = useState(false);

  // Ask the Python server how it's doing (again whenever the page changes,
  // so new API keys and warnings show up without reloading)
  useEffect(() => {
    fetch("/api/health")
      .then((res) => res.json())
      .then((data) => {
        setHealth(data);
        setOffline(false);
      })
      .catch(() => setOffline(true));
  }, [route[0]]);

  const [page, ...rest] = route;
  let content;
  if (!page) content = <Dashboard health={health} />;
  else if (page === "projects" && rest[0]) content = <ProjectEditor key={rest[0]} slug={rest[0]} step={rest[1]} />;
  else if (page === "projects") content = <Projects />;
  else if (page === "voice-lab") content = <VoiceLab tab={rest[0]} health={health} />;
  else if (page === "sounds") content = <SoundLibrary />;
  else if (page === "image-studio") content = <ImageStudio key={rest[0] ?? ""} slug={rest[0]} />;
  else if (page === "script-writer") content = <ScriptWriter key={rest[0] ?? ""} target={rest[0]} />;
  else if (page === "autopilot") content = <Autopilot />;
  else if (page === "competitors") content = <Competitors />;
  else if (page === "publishing") content = <Publishing key={rest[0] ?? ""} slug={rest[0]} />;
  else if (page === "settings") content = <Settings health={health} />;
  else if (page === "soon") content = <ComingSoon tool={rest[0]} />;
  else content = <Dashboard health={health} />;

  return (
    <Shell route={route} health={health} offline={offline}>
      {content}
    </Shell>
  );
}
