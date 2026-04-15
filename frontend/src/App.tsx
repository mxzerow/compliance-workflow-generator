import { Routes, Route } from 'react-router-dom';
import SubmitView from './views/SubmitView';

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<SubmitView />} />
      <Route path="/jobs/:id/progress" element={<div style={{padding:40}}>Progress View — Phase 7</div>} />
      <Route path="/jobs/:id/results" element={<div style={{padding:40}}>Results View — Phase 7</div>} />
    </Routes>
  );
}
