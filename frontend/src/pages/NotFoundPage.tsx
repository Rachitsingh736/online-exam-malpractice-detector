import { Link } from "react-router-dom";

export default function NotFoundPage() {
  return (
    <div className="p-10 text-center">
      <h1 className="text-3xl font-semibold">404</h1>
      <p className="text-slate-500 mt-2">That page does not exist.</p>
      <Link to="/login" className="text-indigo-600 mt-4 inline-block">
        Home
      </Link>
    </div>
  );
}
