import { Link } from "react-router-dom";

export default function ForbiddenPage() {
  return (
    <div className="p-10 text-center">
      <h1 className="text-3xl font-semibold">403</h1>
      <p className="text-slate-500 mt-2">You do not have access to this area.</p>
      <Link to="/login" className="text-indigo-600 mt-4 inline-block">
        Back to login
      </Link>
    </div>
  );
}
