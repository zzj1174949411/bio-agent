import type { Conversation, Project } from "../../api/types";

export function ProjectSidebar({ projects, conversations, onProject, onConversation }: { projects: Project[]; conversations: Conversation[]; onProject: (project: Project) => void; onConversation: (conversation: Conversation) => void }) {
  return <aside className="sidebar"><h1>Bio-Agent</h1><h2>项目</h2>{projects.map((project) => <button className="nav-item" type="button" key={project.id} onClick={() => onProject(project)}>{project.title}</button>)}<h2>对话</h2>{conversations.map((conversation) => <button className="nav-item" type="button" key={conversation.id} onClick={() => onConversation(conversation)}>{conversation.title}</button>)}</aside>;
}
