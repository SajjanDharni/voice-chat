/** The chat WebSocket's messages. Mirrors backend/app/chat/protocol.py. */

export type ClientMessage =
  | { type: 'user_message'; id: string; text: string }
  | { type: 'cancel' }
  | { type: 'ping' }

export type ToolResult = { status: string; [key: string]: unknown }

/** What the agent is doing for the current reply. */
export type AgentStatus =
  | { state: 'thinking' }
  | { state: 'using_tool'; tool: string }
  | { state: 'writing' }

export type ServerMessage =
  | { type: 'session'; session_id: string; agent_id: string }
  | { type: 'status'; reply_to: string; state: 'thinking' | 'using_tool' | 'writing'; tool: string | null }
  | { type: 'assistant_delta'; reply_to: string; text: string }
  | { type: 'tool_call'; reply_to: string; name: string; args: Record<string, unknown> }
  | { type: 'tool_result'; reply_to: string; name: string; result: ToolResult }
  | { type: 'assistant_done'; reply_to: string; cancelled: boolean }
  | { type: 'error'; message: string; reply_to: string | null }
  | { type: 'pong' }

/** Events the backend sends on a voice call's data channel. */
export type CallEvent =
  | { type: 'state'; state: CallState }
  | { type: 'transcript'; id: string; sender: 'contact' | 'agent'; text: string }
  | { type: 'tool_result'; name: string; result: ToolResult }
  | { type: 'interrupted' }
  | { type: 'error'; message: string }

export type CallState = 'listening' | 'hearing' | 'thinking' | 'speaking'
