import { Routes, Route } from 'react-router-dom';
import SubmitView from './views/SubmitView';
import ProgressView from './views/ProgressView';
import ResultsView from './views/ResultsView';

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<SubmitView />} />
      <Route path="/jobs/:id/progress" element={<ProgressView />} />
      <Route path="/jobs/:id/results" element={<ResultsView />} />
    </Routes>
  );
}
