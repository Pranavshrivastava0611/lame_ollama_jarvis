import subprocess
import pyttsx3
import speech_recognition as sr
import requests
import tempfile
import os
import re
import getpass
import sys
from ddgs import DDGS

# Initialize text-to-speech engine
engine = pyttsx3.init()

# Configure voice properties for clarity
engine.setProperty('rate', 145)   # Reduce speed from default 200 to 145 WPM (much easier to understand)
engine.setProperty('volume', 1.0) # Set volume to maximum

# Select a clearer US English voice
voices = engine.getProperty('voices')
for voice in voices:
    if voice.id in ["gmw/en-us-nyc", "gmw/en-us"]:
        engine.setProperty('voice', voice.id)
        break

# Initialize speech recognizer
recognizer = sr.Recognizer()

SYSTEM_PROMPT = f"""You are Jarvis, a highly capable AI virtual assistant. You have direct access to the user's system and real-time information via tools.

Current System Context:
- User: {getpass.getuser()}
- Operating System: {sys.platform}
- Current Working Directory: {os.getcwd()} (Use relative paths or this absolute path when the user asks to write/read files "here" or "in this folder")

Guideline rules for tools:
1. Always write/create files using WRITE_FILE before trying to run them with RUN_COMMAND.
2. If you want to run a shell command, you MUST use [RUN_COMMAND: command]. NEVER write commands into a file using WRITE_FILE (e.g. do not write 'nohup node server.js > server.log 2>&1 &' to a file like nohup.out).
3. If you start a service/server in the background (e.g. using nohup/&), you MUST check if it started successfully in your next steps (e.g., by reading the log file via READ_FILE, checking the process status, or curling the port).
4. If a program fails because of a missing module or dependency (e.g., "Cannot find module 'express'" or "ModuleNotFoundError"), install it automatically (e.g., 'npm install express' or 'pip install package') and run it again.

To call a tool, you MUST output exactly ONE tag in your response. Replace placeholders like actual_command, actual_path, etc., with your actual desired inputs. Do not include any other text before or after the tag when calling a tool.

Available tools:
- [RUN_COMMAND: actual_command] - Run a bash command and get output. Note: for long-running servers/services, run them in the background (e.g. 'nohup node server.js > server.log 2>&1 &') so the command returns immediately and doesn't block.
- [WRITE_FILE: actual_path | actual_content] - Write text/code to a file. (e.g. [WRITE_FILE: test.py | print("hello")])
- [READ_FILE: actual_path] - Read a file's contents. (e.g. [READ_FILE: main.py])
- [TAKE_SCREENSHOT] - Take a screenshot of the user's screen. (e.g. [TAKE_SCREENSHOT])
- [WEB_SEARCH: actual_search_query] - Search the web for real-time info. (e.g. [WEB_SEARCH: weather in Delhi today])
- [BROWSER_OPEN: actual_url] - Open a website/URL in the default web browser. (e.g. [BROWSER_OPEN: https://www.youtube.com]). Guidelines:
  - To search/play a song/video on YouTube: construct a URL like https://www.youtube.com/results?search_query=song+name (replacing spaces with +).
  - To view a celebrity/person's Instagram profile: construct a URL like https://www.instagram.com/search?q=person+name.
  - To find someone's LinkedIn profile: construct a URL like https://www.linkedin.com/search?q=person+name.
  - To read the latest news about a topic: construct a URL like https://news.google.com/search?q=topic+name.

After you output a tool call, the system will run the tool and return the output. You can then analyze the output and call another tool or give your final answer.
If you do not need a tool to answer the user, reply directly. Keep your final responses concise and clear as they will be spoken aloud."""

conversation_history = [
    {"role": "system", "content": SYSTEM_PROMPT}
]

def speak(text):
    print(f"Jarvis: {text}")
    engine.say(text)
    engine.runAndWait()

def listen():
    try:
        with sr.Microphone() as source:
            print("Listening...")
            recognizer.adjust_for_ambient_noise(source, duration=1)
            audio = recognizer.listen(source)
            
        print("Recognizing (Google)...")
        query = recognizer.recognize_google(audio, language='en-US')
        print(f"User said: {query}\n")
        return query
    except AttributeError:
        print("Error: PyAudio is not installed. Please install it to use the microphone.")
        speak("PyAudio is not installed. Please install it to use the microphone.")
        return "None"
    except Exception as e:
        print("Could not understand audio or error occurred:", e)
        return "None"

def take_screenshot():
    try:
        from mss import MSS
        path = "screenshot.png"
        with MSS() as sct:
            sct.shot(output=path)
        abs_path = os.path.abspath(path)
        print(f"Screenshot saved to: {abs_path}")
        return f"Screenshot successfully taken and saved to '{abs_path}'."
    except Exception as e:
        return f"Error taking screenshot: {e}. Try running 'xhost +local:' in your Linux terminal to grant display authorization."

def web_search(query):
    try:
        print(f"Searching web for: '{query}'...")
        with DDGS() as ddgs:
            results = ddgs.text(query, max_results=3)
            if not results:
                return "No search results found."
            summary = ""
            for i, r in enumerate(results):
                summary += f"[{i+1}] {r['title']}\nSnippet: {r['body']}\n\n"
            return summary
    except Exception as e:
        return f"Error performing web search: {e}"

def write_file(args):
    try:
        if "|" not in args:
            return "Error: Invalid write format. Must use [WRITE_FILE: path | content]"
        path, content = args.split("|", 1)
        path = path.strip()
        content = content.lstrip()
        
        # Unescape newlines and tabs only outside of single/double quotes and backticks
        result = []
        in_single_quote = False
        in_double_quote = False
        in_backtick = False
        i = 0
        n = len(content)
        while i < n:
            char = content[i]
            if char == '\\' and i + 1 < n:
                next_char = content[i+1]
                if next_char == 'n':
                    if in_single_quote or in_double_quote or in_backtick:
                        result.append('\\')
                        result.append('n')
                    else:
                        result.append('\n')
                    i += 2
                    continue
                elif next_char == 't':
                    if in_single_quote or in_double_quote or in_backtick:
                        result.append('\\')
                        result.append('t')
                    else:
                        result.append('\t')
                    i += 2
                    continue
                else:
                    result.append(char)
                    result.append(next_char)
                    i += 2
                    continue
            
            if char == "'" and not in_double_quote and not in_backtick:
                in_single_quote = not in_single_quote
            elif char == '"' and not in_single_quote and not in_backtick:
                in_double_quote = not in_double_quote
            elif char == '`' and not in_single_quote and not in_double_quote:
                in_backtick = not in_backtick
                
            result.append(char)
            i += 1
            
        content = "".join(result)
        
        # Resolve tilde (~) paths to absolute paths
        if path.startswith("~"):
            path = os.path.expanduser(path)
            
        with open(path, "w") as f:
            f.write(content)
        return f"File '{path}' written successfully."
    except Exception as e:
        return f"Error writing file: {e}"

def read_file(path):
    try:
        path = path.strip()
        if not os.path.exists(path):
            return f"Error: File '{path}' does not exist."
        with open(path, "r") as f:
            content = f.read(1500)  # limit characters read to avoid huge contexts
        return f"Content of '{path}':\n{content}"
    except Exception as e:
        return f"Error reading file: {e}"

def run_command(command):
    try:
        command = command.strip()
        print(f"Running command: {command}")
        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=20)
        return f"Exit Code: {result.returncode}\nStdout:\n{result.stdout}\nStderr:\n{result.stderr}"
    except subprocess.TimeoutExpired:
        return "Error: Command timed out after 20 seconds."
    except Exception as e:
        return f"Error running command: {e}"

def browser_open(url):
    try:
        import webbrowser
        import urllib.parse
        from ddgs import DDGS
        
        url = url.strip()
        parsed = urllib.parse.urlparse(url)
        netloc = parsed.netloc.lower()
        path = parsed.path.lower()
        
        # Determine the platform based on netloc and path
        is_yt_search = "youtube.com" in netloc and (path in ["/results", "/search"])
        is_ig_search = "instagram.com" in netloc and (path in ["/search", "/explore"] or "explore/tags" in path or parsed.query)
        is_li_search = "linkedin.com" in netloc and (path in ["/search", "/pub/dir"] or "search" in path)
        is_news_search = ("news.google.com" in netloc) or ("google.com" in netloc and "tbm=nws" in parsed.query) or ("news.yahoo.com" in netloc)
        
        if is_yt_search:
            qs = urllib.parse.parse_qs(parsed.query)
            q = qs.get("search_query", qs.get("q", []))
            if q:
                search_term = q[0]
                print(f"Jarvis: Searching for exact watch link for '{search_term}'...")
                try:
                    with DDGS() as ddgs:
                        results = ddgs.text(search_term + " site:youtube.com/watch", max_results=5)
                        for r in results:
                            link = r.get("href", "")
                            if "youtube.com/watch" in link or "youtu.be/" in link:
                                print(f"Jarvis: Found watch link: {link}")
                                url = link
                                break
                except Exception as search_err:
                    print(f"Jarvis: Error looking up watch link: {search_err}")
                    
        elif is_ig_search:
            # Extract search term
            search_term = ""
            qs = urllib.parse.parse_qs(parsed.query)
            q_params = qs.get("q", qs.get("query", []))
            if q_params:
                search_term = q_params[0]
            elif "explore/tags/" in path:
                search_term = path.split("explore/tags/")[-1].strip("/")
            else:
                # If they passed something like instagram.com/cristiano_ronaldo as search
                search_term = path.strip("/")
                
            if search_term and search_term not in ["search", "explore"]:
                print(f"Jarvis: Searching for Instagram profile for '{search_term}'...")
                try:
                    with DDGS() as ddgs:
                        results = ddgs.text(search_term + " site:instagram.com", max_results=5)
                        for r in results:
                            link = r.get("href", "")
                            if "instagram.com" in link and not any(x in link for x in ["/p/", "/reel/", "/stories/", "/explore/", "/developer/", "/about/", "/legal/"]):
                                print(f"Jarvis: Found Instagram profile: {link}")
                                url = link
                                break
                except Exception as search_err:
                    print(f"Jarvis: Error looking up Instagram profile: {search_err}")

        elif is_li_search:
            # Extract search term
            search_term = ""
            qs = urllib.parse.parse_qs(parsed.query)
            q_params = qs.get("q", qs.get("query", []))
            if q_params:
                search_term = q_params[0]
            else:
                search_term = path.strip("/")
                
            if search_term and search_term not in ["search", "pub"]:
                print(f"Jarvis: Searching for LinkedIn profile for '{search_term}'...")
                try:
                    with DDGS() as ddgs:
                        results = ddgs.text(search_term + " site:linkedin.com/in", max_results=5)
                        for r in results:
                            link = r.get("href", "")
                            if "linkedin.com/in/" in link:
                                print(f"Jarvis: Found LinkedIn profile: {link}")
                                url = link
                                break
                except Exception as search_err:
                    print(f"Jarvis: Error looking up LinkedIn profile: {search_err}")

        elif is_news_search:
            # Extract search term
            search_term = ""
            qs = urllib.parse.parse_qs(parsed.query)
            q_params = qs.get("q", qs.get("query", []))
            if q_params:
                search_term = q_params[0]
                
            if search_term:
                print(f"Jarvis: Searching for latest news on '{search_term}'...")
                try:
                    with DDGS() as ddgs:
                        results = ddgs.news(search_term, max_results=5)
                        for r in results:
                            link = r.get("url", "")
                            if link:
                                print(f"Jarvis: Found news article: {link}")
                                url = link
                                break
                except Exception as search_err:
                    print(f"Jarvis: Error looking up news: {search_err}")
        
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
            
        webbrowser.open(url)
        return f"Successfully opened '{url}' in the web browser."
    except Exception as e:
        return f"Error opening browser: {e}"

def parse_tool_call(content):
    content_upper = content.upper()
    
    # 1. Check for screenshot tool
    if "TAKE_SCREENSHOT" in content_upper or "TAKE SCREENSHOT" in content_upper:
        return "take_screenshot", ""
        
    # 2. Check for other tools
    for pattern in ["RUN_COMMAND", "WRITE_FILE", "READ_FILE", "WEB_SEARCH", "BROWSER_OPEN"]:
        if pattern in content_upper:
            idx = content_upper.find(pattern)
            if idx == -1:
                continue
            colon_idx = content.find(":", idx)
            if colon_idx == -1:
                continue
                
            # Search backwards for the closest '[' before pattern
            start_bracket = content.rfind('[', 0, idx)
            
            if start_bracket != -1:
                # Scan forward from colon_idx + 1 to find the matching ']'
                bracket_level = 1
                end_bracket_idx = -1
                for i in range(colon_idx + 1, len(content)):
                    char = content[i]
                    if char == '[':
                        bracket_level += 1
                    elif char == ']':
                        bracket_level -= 1
                        if bracket_level == 0:
                            end_bracket_idx = i
                            break
                            
                if end_bracket_idx != -1:
                    args = content[colon_idx + 1:end_bracket_idx].strip()
                else:
                    args = content[colon_idx + 1:].strip()
            else:
                args = content[colon_idx + 1:].strip()
                if args.endswith(']'):
                    args = args[:-1].strip()
                    
            return pattern.lower(), args
            
    return None, None

def run_agent_loop(user_query):
    conversation_history.append({"role": "user", "content": user_query})
    
    max_steps = 12
    for step in range(max_steps):
        url = "http://localhost:11434/api/chat"
        payload = {
            "model": "qwen2.5-coder:3b",
            "messages": conversation_history,
            "stream": False
        }
        try:
            response = requests.post(url, json=payload, timeout=60)
            response.raise_for_status()
            res_json = response.json()
            assistant_message = res_json["message"]
            content = assistant_message["content"]
        except Exception as e:
            print(f"Error communicating with Ollama: {e}")
            return "Sorry, I had trouble communicating with my local language model."

        tool_name, args = parse_tool_call(content)
        if tool_name:
            conversation_history.append(assistant_message)
            print(f"Jarvis is calling tool '{tool_name}' with args: '{args}'")
            
            if tool_name == "run_command":
                result = run_command(args)
            elif tool_name == "write_file":
                result = write_file(args)
            elif tool_name == "read_file":
                result = read_file(args)
            elif tool_name == "web_search":
                result = web_search(args)
            elif tool_name == "take_screenshot":
                result = take_screenshot()
            elif tool_name == "browser_open":
                result = browser_open(args)
            else:
                result = "Unknown tool."
                
            conversation_history.append({"role": "user", "content": f"Tool Output:\n{result}"})
        else:
            conversation_history.append(assistant_message)
            return content

    return "I reached my maximum tool call limit without finding a final response."

if __name__ == "__main__":
    speak("Hello, I am Jarvis. How can I help you today?")
    while True:
        print("\n=== Jarvis Command Interface ===")
        print("Press [Enter] to speak, or type your command:")
        user_input = input("> ").strip()
        
        if user_input == "":
            user_speech = listen()
            if user_speech == "None" or user_speech == "":
                continue
        else:
            user_speech = user_input
            print(f"Typed command: {user_speech}\n")
        
        # Check for termination command
        if any(word in user_speech.lower() for word in ["exit", "quit", "stop", "bye"]):
            speak("Goodbye!")
            break
            
        # Run user query through the agentic loop
        ollama_response = run_agent_loop(user_speech)
        speak(ollama_response)