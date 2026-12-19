import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";

type Option = { text: string; is_correct: boolean };

export default function QuestionFormPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [topic, setTopic] = useState("");
  const [difficulty, setDifficulty] = useState("Easy");
  const [marks, setMarks] = useState(1);
  const [options, setOptions] = useState<Option[]>([
    { text: "", is_correct: true },
    { text: "", is_correct: false },
    { text: "", is_correct: false },
    { text: "", is_correct: false },
  ]);
  const [error, setError] = useState<string | null>(null);
  const [courseId, setCourseId] = useState("");
  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api<any[]>("/api/teacher/courses") });

  const existing = useQuery({
    queryKey: ["question", id],
    enabled: Boolean(id),
    queryFn: () => api<any>(`/api/teacher/questions/${id}`),
  });

  useEffect(() => {
    if (existing.data) {
      setText(existing.data.text);
      setTopic(existing.data.topic || "");
      setDifficulty(existing.data.difficulty || "");
      setMarks(existing.data.marks);
      setOptions(existing.data.options.map((o: any) => ({ text: o.text, is_correct: o.is_correct })));
      setCourseId(existing.data.course_id || "");
    }
  }, [existing.data]);

  const save = useMutation({
    mutationFn: async () => {
      const payload = { text, topic, difficulty, marks, options, course_id: courseId || null };
      if (id) return api(`/api/teacher/questions/${id}`, { method: "PUT", body: JSON.stringify(payload) });
      return api("/api/teacher/questions", { method: "POST", body: JSON.stringify(payload) });
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["questions"] });
      navigate("/teacher/questions");
    },
    onError: (err: Error) => setError(err.message),
  });

  return (
    <form
      className="card p-6 space-y-4 max-w-3xl"
      onSubmit={(e) => {
        e.preventDefault();
        if (!id && courses.data?.length && !courseId) {
          setError("Select the course this question belongs to.");
          return;
        }
        save.mutate();
      }}
    >
      <h2 className="text-2xl font-semibold">{id ? "Edit question" : "New question"}</h2>
      <label className="block text-sm font-medium">
        Question
        <textarea className="field min-h-28" required value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      <label className="block text-sm font-medium">
        Course
        <select className="field" value={courseId} onChange={(e) => setCourseId(e.target.value)} required={!id}>
        <option value="">{id ? "No course (legacy record)" : "Select a course"}</option>
        {courses.data?.map((c) => (
          <option key={c.id} value={c.id}>
            {c.code} — {c.title}
          </option>
        ))}
        </select>
      </label>
      <div className="grid sm:grid-cols-3 gap-3">
        <input className="field" value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="Topic" />
        <input className="field" value={difficulty} onChange={(e) => setDifficulty(e.target.value)} placeholder="Difficulty" />
        <input className="field" type="number" min={1} value={marks} onChange={(e) => setMarks(Number(e.target.value))} />
      </div>
      <p className="text-sm text-slate-500">Exactly four options and one correct answer.</p>
      {options.map((opt, idx) => (
        <label key={idx} className="flex items-center gap-3">
          <input
            type="radio"
            name="correct"
            checked={opt.is_correct}
            onChange={() =>
              setOptions(options.map((item, i) => ({ ...item, is_correct: i === idx })))
            }
          />
          <input
            className="field flex-1"
            required
            value={opt.text}
            onChange={(e) =>
              setOptions(options.map((item, i) => (i === idx ? { ...item, text: e.target.value } : item)))
            }
            placeholder={`Option ${String.fromCharCode(65 + idx)}`}
          />
        </label>
      ))}
      {error && <p className="text-red-600 text-sm">{error}</p>}
      <button className="btn-primary" disabled={save.isPending}>
        Save question
      </button>
    </form>
  );
}
