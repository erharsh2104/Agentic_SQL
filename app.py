import streamlit as st

# Must be the first Streamlit call
st.set_page_config(page_title='SQL Agent Console', page_icon=':material/database:', layout='centered')

import html
from pathlib import Path
from langchain_community.callbacks.streamlit import StreamlitCallbackHandler
from langchain_community.agent_toolkits.sql.base import create_sql_agent
from langchain_community.agent_toolkits.sql.toolkit import SQLDatabaseToolkit
from sqlalchemy import create_engine
import sqlite3
from langchain_groq import ChatGroq
from urllib.parse import quote_plus
from langchain_community.utilities.sql_database import SQLDatabase
import os
from dotenv import load_dotenv

load_dotenv()

LOCALDB='USE_LOCALDB'
MYSQLDB='USE_MYSQL'
MODEL_NAME='openai/gpt-oss-20b'
AGENT_TYPE='tool-calling'

# ---------- Styling ----------
st.markdown(f"<style>{(Path(__file__).parent/'styles.css').read_text(encoding='utf-8')}</style>",
            unsafe_allow_html=True)

def render_status(slot,database,key_source,online):
    """Draw the readout strip at the top of the page."""
    dot='online' if online else ''
    state='Online' if online else 'Waiting for setup'
    cells=[('Database',html.escape(database)),
           ('Model',html.escape(MODEL_NAME)),
           ('Agent',html.escape(AGENT_TYPE)),
           ('API key',html.escape(key_source)),
           ('Status',f'<span class="status-dot {dot}"></span>{state}')]
    body=''.join(f'<div class="readout-cell"><div class="readout-key">{k}</div>'
                 f'<div class="readout-val">{v}</div></div>' for k,v in cells)
    slot.markdown(f'<div class="readout">{body}</div>',unsafe_allow_html=True)

st.markdown('<h1 class="console-title">SQL Agent Console</h1>'
            '<p class="console-sub">Ask questions about your data in plain English. '
            'The agent reads the schema, writes the SQL, runs it and explains the result.</p>',
            unsafe_allow_html=True)
status_slot=st.empty()

# ---------- Sidebar: data source ----------
st.sidebar.markdown('<div class="side-title">Data source</div>',unsafe_allow_html=True)

radio_option=['Use SQLite3 Database(student.db)','Connect to MySQL Database']

selected_option=st.sidebar.radio('Choose the database you want to chat with',options=radio_option)

if selected_option=='Connect to MySQL Database':
    db_uri=MYSQLDB
    mysql_host=st.sidebar.text_input('Provide MySQL Hostname',value='localhost')
    mysql_user=st.sidebar.text_input('Provide MySQL Username',value='root')
    mysql_password=st.sidebar.text_input('Provide MySQL Password',type='password')
    mysql_db=st.sidebar.text_input('Provide MySQL Database Name')
    db_label=f'MySQL, {mysql_db}' if mysql_db else 'MySQL, not set'

else:
    db_uri=LOCALDB
    db_label='SQLite, read-only'

# ---------- Sidebar: model access ----------
def get_default_groq_key():
    # Developer's shared key: Streamlit secrets first, then environment / .env
    try:
        key=st.secrets.get('GROQ_API_KEY')
    except Exception:
        key=None
    return key or os.getenv('GROQ_API_KEY')

default_groq_api=get_default_groq_key()

st.sidebar.markdown('<div class="side-title">Model access</div>',unsafe_allow_html=True)
user_groq_api=st.sidebar.text_input(
    'Provide with the Groq API Key:' + (' (optional)' if default_groq_api else ''),
    type='password')

# A key typed by the user always takes priority over the shared default key
groq_api=user_groq_api or default_groq_api
key_source='Your key' if user_groq_api else 'Shared key'

if not groq_api:
    render_status(status_slot,db_label,'Not set',False)
    st.info('Enter your Groq API key in the sidebar to start.')
    st.stop()

if not user_groq_api:
    st.sidebar.caption('Using the app default Groq key. Enter your own to avoid shared rate limits.')

render_status(status_slot,db_label,key_source,False)

model=ChatGroq(model=MODEL_NAME,api_key=groq_api,streaming=True)

@st.cache_resource(ttl=7200)
def configure_db(db_uri,mysql_host=None,mysql_user=None,mysql_password=None,mysql_db=None):
    if db_uri==LOCALDB:
        dbfilepath=(Path(__file__).parent/'student.db').absolute()
        creator=lambda: sqlite3.connect(f"file:{dbfilepath}?mode=ro",uri=True)
        return SQLDatabase(create_engine('sqlite:///',creator=creator))

    elif db_uri==MYSQLDB:
        if not (mysql_host and mysql_user and mysql_password and mysql_db):
            st.error('Please Provide all MySQL connection Details')
            st.stop()
        encoded_password=quote_plus(mysql_password)
        connection_str=f"mysql+mysqlconnector://{mysql_user}:{encoded_password}@{mysql_host}/{mysql_db}"

        try:
            db=SQLDatabase(create_engine(connection_str))
            st.success(f'Succesfully Connected to MySQL Database !!')
            return db
        except Exception as e:
            st.error(f"Failed to connect to MySQl:{e}")
            st.stop()

if db_uri==MYSQLDB:
    db=configure_db(db_uri,mysql_host,mysql_user,mysql_password,mysql_db)
else:
    db=configure_db(db_uri)

render_status(status_slot,db_label,key_source,True)

toolkit=SQLDatabaseToolkit(db=db,llm=model)

agent=create_sql_agent(llm=model,toolkit=toolkit,verbose=True,agent_type=AGENT_TYPE)

# ---------- Chat ----------
AVATARS={'assistant':':material/memory:','user':':material/person:'}

clear_history=st.sidebar.button('Clear chat history')

if 'messages' not in st.session_state or clear_history:
    st.session_state['messages']=[{'role':'assistant','content':'Connected. Ask a question about your data, for example: "Who scored the highest marks?"'}]

for msg in st.session_state['messages']:
    st.chat_message(msg['role'],avatar=AVATARS.get(msg['role'])).write(msg['content'])

user_query=st.chat_input(placeholder='Ask a question about the database...')

if user_query:
    st.session_state['messages'].append({'role':'user','content':user_query})
    st.chat_message('user',avatar=AVATARS['user']).write(user_query)

    with st.chat_message('assistant',avatar=AVATARS['assistant']):
        streamlit_callback=StreamlitCallbackHandler(st.container())
        response=agent.run(user_query,callbacks=[streamlit_callback])
        st.session_state['messages'].append({'role':'assistant','content':response})
        st.write(response)
