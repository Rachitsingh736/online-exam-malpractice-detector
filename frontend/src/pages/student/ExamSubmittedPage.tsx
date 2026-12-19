import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { formatWhen } from "../../lib/utils";

export default function ExamSubmittedPage() {
  const { attemptRef } = useParams();
  const { data, isLoading, isError, isFetching, refetch } = useQuery({
    retry: false,
    queryKey: ["result", attemptRef],
    queryFn: () => api<any>(`/api/student/attempts/${attemptRef}/result`),
  });
  if (isLoading) return <p>Loading receipt…</p>;
  if (isError || !data) {
    return (
      <div className="card p-6 space-y-3 max-w-xl">
        <p role="alert">Could not load the receipt. Reconnect and check the submission status.</p>
        <button type="button" className="btn-primary" disabled={isFetching} onClick={() => void refetch()}>Retry receipt</button>
        <Link className="btn-ghost" to="/student/dashboard">Back to dashboard</Link>
      </div>
    );
  }
  return (
    <div className="card p-6 space-y-3 max-w-xl">
      <h2 className="text-2xl font-semibold">Submission received</h2>
      <p className="text-sm text-slate-500">Reference {data.attempt_ref}</p>
      <p>Status: {data.status}</p>
      <p>Submitted: {formatWhen(data.submitted_at)}</p>
      {data.results_released ? (
        <p className="text-lg font-medium">
          Score {data.obtained_marks}/{data.total_marks}
        </p>
      ) : (
        <p>{data.message}</p>
      )}
      <div className="flex gap-3">
        <Link to="/student/dashboard" className="text-indigo-600 text-sm">
          Back to dashboard
        </Link>
        <Link to="/student/results" className="text-indigo-600 text-sm">
          My results
        </Link>
      </div>
    </div>
  );
}
