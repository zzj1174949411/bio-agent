import type {ApiClient} from '../../api/client';
import {ConnectionManager} from '../models/ConnectionManager';
import './model-center.css';
export function ModelCenter({api}:{api:ApiClient}) { return <ConnectionManager api={api}/>; }
