import { Compass } from "lucide-react";
import { Link } from "react-router-dom";
import { EmptyState } from "../components/ui";

export default function NotFound() {
  return (
    <div className="card">
      <EmptyState icon={Compass} title="Page not found" description="The page you're looking for doesn't exist."
                  action={<Link to="/" className="btn-primary">Back to dashboard</Link>} />
    </div>
  );
}
