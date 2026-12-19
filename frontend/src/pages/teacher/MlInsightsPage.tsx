import { useQuery } from "@tanstack/react-query";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, BarChart, Bar } from "recharts";
import { api } from "../../lib/api";
import { ErrorBanner, PageHeader, StatCard } from "../../components/ui";

export default function MlInsightsPage() {
  const status = useQuery({ queryKey: ["ml-status"], queryFn: () => api<any>("/api/teacher/ml-status") });
  const insights = useQuery({ queryKey: ["ml-insights"], queryFn: () => api<any>("/api/teacher/ml-insights") });
  if (status.isLoading || insights.isLoading) return <p>Loading ML Lab…</p>;
  if (status.isError) {
    return <ErrorBanner title="Could not load ML Lab status" body={(status.error as Error).message} onRetry={() => void status.refetch()} />;
  }
  if (insights.isError) {
    return <ErrorBanner title="Could not load ML Lab analytics" body={(insights.error as Error).message} onRetry={() => void insights.refetch()} />;
  }
  const report = insights.data?.report;
  const plots = insights.data?.plot_data;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Experimental"
        title="Machine Learning Lab"
        subtitle="PCA, K-Means, Random Forest, and SVM trained on simulated_suspicious proxy labels. These numbers are not confirmed cheating-detection accuracy."
      />
      <div className="rounded-2xl border border-indigo-100 bg-indigo-50 p-4 text-sm text-indigo-950">{status.data?.message}</div>
      {!insights.data?.available && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950" role="status">
          {insights.data?.message || "ML Lab has no analytics to show."}
        </div>
      )}
      {insights.data?.available && !plots && (
        <p className="text-sm text-slate-600">Metrics were found, but plot_data.json is not in the artifacts directory, so the charts are not shown.</p>
      )}
      {report && (
        <>
          <p className="text-sm text-slate-600">{insights.data.disclaimer}</p>
          {Number.isInteger(report.n_test) && (
            <p className="text-sm text-slate-700">
              {report.n_train} training · {report.n_val} validation · {report.n_test} held-out rows
              {report.data_origin && ` · ${report.data_origin}`}
            </p>
          )}
          <div className="grid sm:grid-cols-3 gap-4">
            <StatCard label="Selected classifier" value={report.selected_classifier} />
            <StatCard label="Validation F1" value={report.validation?.selected?.f1?.toFixed(3)} />
            <StatCard label="Held-out FPR" value={report.test?.selected?.false_positive_rate?.toFixed(3)} />
          </div>
          <div className="card p-4 overflow-x-auto">
            <table className="w-full min-w-[650px] text-sm">
              <thead>
                <tr className="text-left text-slate-500">
                  <th className="py-2">Model</th>
                  <th>Val Acc</th>
                  <th>Val P</th>
                  <th>Val R</th>
                  <th>Val F1</th>
                  <th>Test accuracy</th>
                  <th>Test F1</th>
                  <th>Test AUC</th>
                </tr>
              </thead>
              <tbody>
                {["RF", "SVM"].map((name) => (
                  <tr key={name} className="border-t">
                    <td className="py-2">{name}</td>
                    <td>{report.validation?.[name]?.accuracy?.toFixed(3)}</td>
                    <td>{report.validation?.[name]?.precision?.toFixed(3)}</td>
                    <td>{report.validation?.[name]?.recall?.toFixed(3)}</td>
                    <td>{report.validation?.[name]?.f1?.toFixed(3)}</td>
                    <td>{report.test?.[name]?.accuracy?.toFixed(3) ?? "—"}</td>
                    <td>{report.test?.[name]?.f1?.toFixed(3)}</td>
                    <td>{report.test?.[name]?.roc_auc?.toFixed(3) ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {plots?.pca_points && (
            <div className="card p-4 h-80">
              <h3 className="font-semibold mb-2">PCA projection (train), colored by K-Means cluster</h3>
              <ResponsiveContainer>
                <ScatterChart>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="x" name="PC1" type="number" />
                  <YAxis dataKey="y" name="PC2" type="number" />
                  <Tooltip />
                  <Scatter data={plots.pca_points.filter((p: any) => p.cluster === 0)} fill="#5b5ce6" />
                  <Scatter data={plots.pca_points.filter((p: any) => p.cluster === 1)} fill="#0f766e" />
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          )}
          {plots?.rf_curves?.roc && (
            <div className="card p-4 h-80">
              <h3 className="font-semibold mb-2">Held-out ROC (proxy labels)</h3>
              <ResponsiveContainer>
                <LineChart data={plots.rf_curves.roc}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="fpr" type="number" domain={[0, 1]} />
                  <YAxis dataKey="tpr" type="number" domain={[0, 1]} />
                  <Tooltip />
                  <Line dataKey="tpr" name="RF" dot={false} stroke="#4f46e5" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
          {plots?.feature_importances && (
            <div className="card p-4 h-80">
              <h3 className="font-semibold mb-2">Random Forest importances</h3>
              <ResponsiveContainer>
                <BarChart data={Object.entries(plots.feature_importances).map(([name, value]) => ({ name, value }))}>
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-25} textAnchor="end" height={80} />
                  <YAxis />
                  <Tooltip />
                  <Bar dataKey="value" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
          <p className="text-xs text-slate-500">
            PCA explained variance: {report.pca_explained_variance_ratio?.map((v: number) => v.toFixed(3)).join(", ")}. {report.kmeans_note}
          </p>
          <div className="grid md:grid-cols-2 gap-4">
            {insights.data.charts?.pca_kmeans && <img src={insights.data.charts.pca_kmeans} alt="PCA K-Means" className="card p-2 bg-white" />}
            {insights.data.charts?.confusion_matrices && (
              <img src={insights.data.charts.confusion_matrices} alt="Confusion matrices" className="card p-2 bg-white" />
            )}
          </div>
        </>
      )}
    </div>
  );
}
