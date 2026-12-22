export function variants(row,task){
  let raw=row.value;
  try{raw=JSON.parse(raw)}catch{}
  const list=[{name:"base",value:row.value}];
  const fixture=(name,replace)=>list.push({name,value:{...(raw&&typeof raw==="object"?raw:{}),...replace}});
  const ids=Array.from({length:7},(_,i)=>"10000000-0000-4000-8000-"+String(i+1).padStart(12,"0"));
  const shots=ids.slice(2).map((shot_uuid,i)=>({shot_uuid,number:i+1,name:"e201s00"+(i+1)+"c001__",revision:1}));
  const catalog={schema:"hmb-shot-routing-catalog",version:1,publisher_instance_uuid:ids[0],channel_uuid:ids[1],generation:1,metadata_sha256:"a".repeat(64),shots};
  const shot={channel_uuid:ids[1],...shots[0]};
  const linked={shot,shot_catalog:catalog,shot_catalog_live:true,shot_manager:true,shot_editor_expanded:true};
  const pixel="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/vN8AAAAASUVORK5CYII=";
  const long="장면_테스트_긴_이름_".repeat(14);
  const assetList=[1,2,3].map(n=>({asset_library_id:"catalog-"+n,asset_id:"asset-"+n,source_uid:"source-"+n,image_name:"Source "+n,
    source_kind:"user",import_index:n,path:"C:/fixture/source-"+n+".png",thumbnail_url:pixel,selected:n<3,selection_order:n<3?n:0,
    media_signature:String(n).repeat(64),width:64,height:32}));
  const project={project_id:"showA",project_uid:"project-a",project_root:"C:/synthetic/showA/Ai_Ct_audio"};
  const track={instance_id:"clip-1",source_uid:"sound-1",relative_path:"Dialogue/voice.wav",name:"Voice",role:"Dialogue",purpose:"both",
    channel_uuid:"",shot_uuid:"",duration_seconds:1,in_seconds:0,out_seconds:null,start_seconds:0,gain_db:0,enabled:true,loop:false,lipsync:false,
    transcript:"fixture",target:"speaker",preview_url:"/tone.wav"};
  switch(row.parameter){
  case "HMB_IMAGE_GENERATION_GALLERY":
    fixture("images",{kind:"gallery",images:[1,2,3].map(n=>({id:"image-"+n,url:"http://127.0.0.1:8912/images/"+n,name:"sample-"+n})),
       selected_image_id:"image-1",selection_explicit:true,gallery_runtime_id:"a".repeat(32),gallery_revision:3});
    break;
  case "HMB_IMAGE_BASH_UI":
    fixture("retry",{schema:"hmb-image-bash-header-v1",preparation:{phase:"failed",editor_snapshot_id:"sample"},locked:false});
    break;
  case "bash_image":{
    const layer=(id,type,order,x)=>({id,type,src:pixel,order,x,y:1,width:2,height:2,scaleX:1,scaleY:1,visible:true,opacity:1,name:id});
    fixture("editor",{value:pixel,name:"fixture",meta:{created_at:"old-commit",hmb_canvas:{width:4,height:2,background_color:"#ffffff"},
      input_images:[{id:"asset",url:pixel}],konva_json:{images:[layer("asset","image",1,1),layer("brush","brush",2,3)],lines:[]},
      hmb_image_bash:{editor_snapshot_id:"sample",source_bindings:[{source_uid:"source-1",input_id:"asset"}]}},
      HMB_IMAGE_BASH_UI:{schema:"hmb-image-bash-header-v1",preparation:{phase:"ready",editor_snapshot_id:"sample"}}});
    break;
  }
  case "HMB_IMAGE_ASSET_STATE":
    fixture("assets",{project_root:"C:/fixture/Ai_Ct_image/showA",project_id:"showA",project_uid:"fixture-project",
      edit_transport_schema:"hmb-image-asset-edit-v1",selected_source_view:"user",assets:assetList,
      shot_routing:{...raw.shot_routing,shots:shots.map((s,i)=>({...s,selected_source_uids:["source-"+(i+1)]})),active_shot_uuid:shot.shot_uuid,expanded:true}});
    break;
  case "HMB_IMAGE_LOADER_UI":
    fixture("long-loaded",{kind:"image-loader",name:long+".png",state:"ready",url:"http://127.0.0.1:8912/images/long"});
    break;
  case "HMB_SOUND_UI_STATE":
    fixture("tracks",{...project,revision:1,projects:[project],assets:[{source_uid:"sound-1",name:"Voice",relative_path:track.relative_path,
      role:"Dialogue",extension:".wav",preview_url:track.preview_url}],shot:{channel_uuid:"",shot_uuid:""},shot_catalog:{shots:[]},
      tracks:[track,{...track,instance_id:"clip-2",start_seconds:1}],busy:false,status:"Ready",ack_command_id:""});
    fixture("busy",{...project,projects:[project],busy:true,tracks:[track]});
    break;
  case "HMB_PICKER_STATE":{
    const nodes=["Fixture","Scene:Actor","Prop"].map((name,i)=>({name,full_path:"|ROOT|"+name+":Root",maya_uuid:"id-"+i}));
    const scene={native_read_ready:true,scene_path:"C:/fixture.mb",scene_request_path:"C:/fixture.mb",scene_stage:"OUTLINER_READY",
      start_frame:101,end_frame:220,current_frame:143,source_fps:24,selected_camera:"|CAM|Camera01",
      cameras:["Camera01","Camera02"].map(name=>({name,full_path:"|CAM|"+name,renderable:true})),outliner_nodes:nodes,
      slot_assignments:[{video_slot:1,bindings:nodes.map((r,i)=>({group_name:r.name,full_dag_path:r.full_path,maya_uuid:r.maya_uuid,
        video_slot:1,enabled:true,color:["Dusty Plum","Sky Blue","Green"][i]}))}]};
    const ready={...scene,language:"ko",state_writer:"python",state_revision:10,runtime_instance_id:"picker-output-controls",
      active_slot_count:1,status:"OUTLINER_READY",original_enabled:true,mask_enabled:true,depth_enabled:false,motion_guide_enabled:false,
      shot_publisher_instance_uuid:ids[0],channel_uuid:ids[1],shot_uuid:shot.shot_uuid,active_picker_shot_uuid:shot.shot_uuid,
      picker_scene_owner_uuid:shot.shot_uuid,shot_selections:shots,picker_shots:shots.map(({shot_uuid,...s})=>({...s,workspace_uuid:shot_uuid,bound_shot_uuid:shot_uuid})),
      picker_scene_states:Object.fromEntries(shots.map(s=>[s.shot_uuid,scene])),workspace_view:"expanded"};
    fixture("outliner",ready);
    fixture("expanded-no-scene",{...ready,scene_stage:"",scene_request_path:"",scene_path:"",native_read_ready:false,slot_assignments:[],
        status:"",outliner_nodes:[],picker_scene_states:{}});
    break;
  }
  case "HMB_ANALYSIS_UI_STATE":{
    const sources=["video","audio","image"].map(kind=>({kind,source_id:kind+":example",name:"fixture."+({video:"mov",audio:"wav",image:"png"}[kind])}));
    for(const role of ["before","after"])fixture(role,{role,revision:3,shots,channel_uuid:ids[1],shot_uuid:shot.shot_uuid,
      sources,source:{...sources[0],frame_count:240,frame_rate:24},slot:{kind:"video",origin:"prompt",source_id:"video:example",
        frame_ranges:[{start:0,end:95}],guidance:"",categories:[]},categories:["camera","motion","cut_timing","effect_shape","effect_timing"]});
    break;
  }
  case "HMB_FINISH_LOOK_UI_STATE":
    fixture("linked",{...linked,ui_transport:undefined,remote_connected:false});
    fixture("remote-locked",{...linked,ui_transport:undefined,remote_connected:true,shot_edit_locks:[shot]});
    break;
  case "HMB_AGENT_UI":
    fixture("linked",linked);
    fixture("only",{execution_mode:"only",shot_manager:false,shot:{}});
    fixture("only-busy",{execution_mode:"only",shot_manager:false,shot:{},execution_phase:"running"});
    fixture("manual-rebind",{...linked,manual_rebind:{required:true,status:"required",source_node_name:"Fixture Input",expected_source_digest:"b".repeat(64)}});
    break;
  case "HMB_UI_STATE":
    fixture("multishot",{...linked,multi_shot_enabled:true,mode:"shot",text:{PROJECT_STYLE_LOOK:long,SCENE_CONTEXT:"scene",VIDEO_VFX:"fixture"}});
    break;
  case "HMB_SEEDANCE_SHOT_UI":{
    const draft={visible:true,action:"Draft 480p",final_available:true,final_visible:true,source_completed:true,
        preview_available:true,job_id:"job-"+"4".repeat(32),effective_resolution:"480p",busy:false};
    const ready={...linked,execution_mode:"shot",requested_mode:"shot",execution_mode_revision:1,execution_mode_state_revision:1,
      execution_mode_instance:"a".repeat(32),pending_shot:shot,generation:{schema:"hmb-seedance-generation-preview",version:1,
        phase:"succeeded",job_id:"job-"+"3".repeat(32),media_revision:3,has_existing_video:true},draft};
    fixture("draft",ready);
    fixture("draft-busy",{...ready,draft:{...draft,busy:true,final_busy:true,final_resolution:"1080p",final_state:"running"}});
    fixture("draft-cancel",{...ready,draft:{...draft,busy:true,final_busy:true,active_job_id:"job-"+"6".repeat(32),
        final_resolution:"1080p",final_state:"running",cancel_available:true}});
    fixture("only",{...ready,requested_mode:"only",execution_mode:"only",shot:{channel_uuid:"",shot_uuid:"",number:1,name:"Only"}});
    break;
  }
  case "HMB_SEEDANCE_ONLY_SHOT_UI":
    fixture("only-picker",{schema:"hmb-seedance-only-shot-ui",action_protocol:2,node_name:"Offline Seedance",execution_mode:"only",
      execution_mode_instance:"a".repeat(32),execution_mode_state_revision:41,production_shot_code:"",production_shot_project:""});
    break;
  case "HMB_SEEDANCE_GALLERY":
    fixture("gallery",{runtime_id:"a".repeat(32),revision:1,items:["a","b","c","d","e"].map((k,i)=>({
      id:k.repeat(32),label:"e201_s00"+i,model:i?"Kling":"Seedance",video_url:"http://127.0.0.1:7564/external/"+k+".mp4",
      thumbnail_url:"http://127.0.0.1:7564/workspace/"+k+".png",can_report:i<3,reported:i===3,reason:i===4?"원본 없음":""}))});
    break;
  case "HMB_COLOR_LUT_UI_STATE":{
    const manual={project_id:"showA",manual_project:{id:"showA",name:"Fixture A"},upload_group_status:"confirmed",
      upload_group:{id:"grp-fixture",name:"Fixture Group"},manual_episode:"e201",upload_episodes:["e201","e202"],
      upload_projects:[{id:"showA",name:"Fixture A",display_name:"showA"},{id:"showB",name:"Fixture B",display_name:"showB"}],
      source:{path:"C:/synthetic/video.mp4",name:"video.mp4"},result:{},web_upload:{enabled:true,phase:"ready",reason:"fixture"}};
    fixture("manual",manual);
    fixture("bound",{...manual,...linked,project:{name:"Fixture A"},source:{...manual.source,...shot}});
    fixture("mybox-uploader",{...manual,project_id:"my-box",manual_project:{id:"my-box",name:"My Box"},manual_episode:"",
      upload_projects:[...manual.upload_projects,{id:"my-box",name:"My Box"}]});
    break;
  }
  default:
    if(row.parameter.startsWith("HMB_AGENT_SHOT_ROW_")){
      const n=Number(row.parameter.slice(-1));
      fixture("assigned",{shot:{...shots[n-1],channel_uuid:ids[1]},selected:n===1,expanded:n===1,status:""});
    }
  }
  if(task==="24-compact"){
    if(row.parameter==="HMB_PICKER_STATE"){
      return [{name:"collapsed-shots",match:"picker-shot-activate|picker-shot-rename",value:{...list[1].value,workspace_view:"compact"},fresh:true}];
    }
    if(row.parameter==="HMB_SOUND_UI_STATE"){
      return [{name:"single-audio",match:"button:shot\\|",value:{...list[1].value,tracks:[track]},fresh:true}];
    }
    if(/^HMB_AGENT_SHOT_ROW_[2-5]$/.test(row.parameter)){
      return [{name:"current-row",match:"button:agent-shot=",value:{...list[1].value,selected:true,expanded:true},fresh:true}];
    }
    return [];
  }
  if(task==="24-tree"){
    if(row.parameter==="HMB_IMAGE_ASSET_STATE")return [{name:"registration-ready",match:"registration-submit",value:list[1].value,fresh:true,register:true}];
    if(row.parameter==="HMB_SEEDANCE_GALLERY"){
      const value=list[1].value;
      const items=Array.from({length:50},(_,i)=>({...value.items[0],id:String(i+1).padStart(32,"0"),label:"Sample "+(i+1),
        video_url:"http://127.0.0.1:7564/external/"+i+".mp4",thumbnail_url:"http://127.0.0.1:7564/workspace/"+i+".png"}));
      return [{name:"gallery-scroll",match:"gallery-shift|gallery-expand",value:{...value,items},fresh:true,settle:170}];
    }
    if(row.parameter==="HMB_PICKER_STATE"){
      const base=list[1].value;
      const [parent,mesh,leaf]=base.outliner_nodes;
      const nodes=[{...parent,child_count:1},{...mesh,depth_meshes:[{name:"bodyMesh",full_path:mesh.full_path+"|bodyMesh",node_kind:"mesh"}]},
        {...leaf,parent_path:parent.full_path}];
      return [{name:"outliner-nested",match:"toggle-path|depth-toggle-path|depth-mesh",value:{...base,outliner_nodes:nodes},
        fresh:true,expandPicker:true}];
    }
    return [];
  }
  if(task==="24-selection"){
    if(row.parameter==="HMB_SEEDANCE_ONLY_SHOT_UI"){
      const catalog={available:true,project_id:"fixture-a",projects:[{id:"fixture-a",label:"Sample"}],
        tasks:shots.slice(0,2).map(s=>({episode:"e201",source_name:s.name,artist:"Fixture",status:"Work"}))};
      return [{name:"only-cgt",catalog,match:"hmb-project-shot|refresh\\||confirm\\||선택 추가|선택 해제|선택됨",value:list[1].value,fresh:true}];
    }
    if(row.parameter==="HMB_PICKER_STATE"){
      const videos=shots.map((s,i)=>({video_uid:"clip-"+i,source_uid:"clip-"+i,video_path:"C:/fixture/clip"+i+".mp4",
        video_url:"http://127.0.0.1:8912/missing-"+i+".mp4",picker_shot_uuid:s.shot_uuid,width:96,height:64,frame_count:48,duration_seconds:2}));
      const base={...list[1].value,videos,preview_video_uid:"clip-0",selected_video_uid:"clip-0",viewport_mode:"video",
        picker_shots:shots.map((s,i)=>({...s,workspace_uuid:s.shot_uuid,bound_shot_uuid:s.shot_uuid,
          video_asset_uids:["clip-"+i],selected_video_uids:["clip-"+i],preview_video_uid:"clip-"+i,revision:1}))};
      return [
        {name:"choose-clip",fresh:true,expandPicker:true,clipChoice:true,match:"append_concatenate_source",value:{...base,
          video_tools_by_shot:{[shot.shot_uuid]:{active_tool:"concatenate",concatenate:{input_uids:["clip-0"],inputs:[videos[0].video_path]}}}}},
        {name:"failed-preview",match:"retry-picker-preview-load",value:base,fresh:true,expandPicker:true,previewFailure:true}
      ];
    }
    return [];
  }
  if(task==="24-media"){
    const extra=[];
    const add=(name,match,value={},flags={})=>extra.push({name,match,value:{...(list[1]?.value||raw),...value},fresh:true,settle:260,...flags});
    const url="http://127.0.0.1:8912/color.mp4";
    if(row.parameter==="HMB_PICKER_STATE"){
      const snapshots=[1,2].map(i=>({snapshot_uid:"snapshot-"+i,url:"http://127.0.0.1:8912/images/snapshot-"+i,
        path:"C:/fixture/sample-"+i+".png",frame:101+i,created_at_ms:1000+i,sha256:String(i).repeat(64)}));
      const videos=shots.map((s,i)=>({video_uid:"clip-"+i,source_uid:"clip-"+i,video_path:"C:/fixture/clip"+i+".mp4",video_url:url,
        picker_shot_uuid:s.shot_uuid,width:96,height:64,frame_count:48,duration_seconds:2}));
      const base={videos,preview_video_uid:"clip-0",selected_video_uid:"clip-0",
        picker_shots:shots.map((s,i)=>({...s,workspace_uuid:s.shot_uuid,bound_shot_uuid:s.shot_uuid,
          video_asset_uids:["clip-"+i],selected_video_uids:["clip-"+i],preview_video_uid:"clip-"+i,revision:1}))};
      add("snapshots","snapshot-prev|snapshot-next|delete-snapshot",{...base,snapshots,active_snapshot_uid:"snapshot-1",viewport_mode:"snapshot"},{expandPicker:true,blob:true});
      add("playback","video-play-toggle",{...base,viewport_mode:"video"},{expandPicker:true,blob:true});
      add("append-clip","append_concatenate_source",{...base,
        video_tools_by_shot:{[shot.shot_uuid]:{active_tool:"concatenate",concatenate:{input_uids:["clip-0"],inputs:[videos[0].video_path]}}}},{expandPicker:true,selectClip:true});
      const emptyTargets=Object.fromEntries(Object.entries(list[1].value.picker_scene_states).map(([id,scene],i)=>[id,i?{...scene,slot_assignments:[]}:scene]));
      add("copy-colors","copy-number=2|copy-apply",{picker_scene_states:emptyTargets},{expandPicker:true});
    }
    if(row.parameter==="HMB_COLOR_LUT_UI_STATE"){
      const media={id:"vid-a",path:"C:/fixture/clip.mp4",name:"Test clip",url,width:96,height:64,fps:24,duration:2,frames:48};
      const base={source:media,gallery:[media],timeline:[{id:media.id,b:1,e:24},{id:media.id,b:25,e:46}],output:{codec:"hevc10",manual_output_enabled:true,path:"C:/synthetic/tmp.mp4"}};
      add("lut-controls","cut-tab=upload|button:play\\||button:step\\||export-local|cut-prev|cut-next|cut-play|cut-split|cut-mute|cut-copy|view=boundary",base,{blob:true});
      add("lut-stop","cut-tab=upload|action=cancel",{...base,status:{phase:"exporting",progress:.35}},{blob:true});
      add("lut-lossless","cut-tab=upload|action=export",{...base,output:{...base.output,codec:"ffv1"}},{blob:true});
    }
    return extra;
  }
  if(task==="24-modal"){
    if(row.parameter==="broker_server_url"){
      return [{name:"broker-modal",match:"broker",value:"",broker:true,fresh:true}];
    }
    return [];
  }
  if(task==="24-edges"){
    const extra=[];
    const add=(name,match,value={},flags={})=>extra.push({name,match,value:{...(list[1]?.value||raw),...value},fresh:true,...flags});
    if(row.parameter==="HMB_IMAGE_ASSET_STATE"){
      add("bash-workspace","image-bash-tab|asset-add|registration-bash-add|registration-cancel",{
        image_bash_workspace:{workspace_id:ids[6],revision:1,instances:[]},image_bash_active:true});
      add("current-folder","project-reload|refresh-scope",{
        selected_source_view:"project",root_edit_enabled:true,folders:["characters"],selected_folder_path:"characters",
        assets:[{...assetList[0],source_kind:"project",registered:true,relative_path:"characters/asset1.png",asset_project_uid:"fixture-project"}]});
      extra.push({name:"base-compact",match:"compact-shot-tab|compact-shot-add",value:row.value,compact:true,fresh:true});
      add("site-removal","project-set|pf-site|pf-remove|pf-close",{site_settings:{
        selected_site_id:"copy",write_site_id:"hq",generation:1,revision:"1".repeat(64),links:[{id:"copy",root:"C:/synthetic/second",name:"Secondary"}]}});
    }
    return extra;
  }
  if(task==="24-more"){
    const extra=[];
    const add=(name,match,value={},flags={})=>extra.push({name,match,value:{...(list[1]?.value||raw),...value},...flags});
    if(row.parameter==="HMB_IMAGE_ASSET_STATE"){
      add("compact","compact-shot|shot-add|shot-tab|shot-rename|shot-delete",{},{compact:true});
      const items=Array.from({length:101},(_,i)=>({...assetList[0],asset_library_id:"item-"+i,asset_id:"id-"+i,source_uid:"source-"+i,
        import_index:i+1,image_name:"Fixture "+i,path:"C:/fixture/sample-"+i+".png",selected:false,selection_order:0}));
      add("many-images","assets-more|assets-previous",{assets:items});
      add("editable","asset-edit|registration-|asset-key",{my_upload_only:true,selected_source_view:"project",asset_view_mode:"detail",assets:[{...assetList[0],relative_path:"characters/asset1.png",source_kind:"project",registered:true,registration_revision:"f".repeat(64),
        image_main_type:"Character",image_sub_type:"Main",source_type:"Character",asset_project_uid:"fixture-project"}]});
      add("cleanup-review","refresh-review|refresh-cleanup",{asset_refresh_review:{request_id:"mock-cleanup",status:"review",safe_to_clean:true,
        missing_count:1,project_root:"C:/fixture/Ai_Ct_image/showA",project_id:"showA",removed_count:0,missing_paths:["absent.png"]}});
    }
    if(row.parameter==="HMB_IMAGE_BASH_UI"){
      add("error-retry","bash-retry",{schema:"hmb-image-bash-header-v1",locked:false,image_count:2,bound_source:"Assets",
        sources:[{id:"Assets",label:"Assets",workspace_id:"workspace",source_instance_id:"source-instance"}],
        preparation:{schema:"hmb-image-bash-preparation-v1",phase:"error",ready:false,workspace_id:"workspace",workspace_revision:5,
            channel_uuid:"channel",node_instance_uuid:"bash-instance",requested_count:5,prepared_count:0,error:"synthetic error"},
        route:{connected:true,source_node_name:"Assets",target_node_name:"Bash",source_parameter:"IMAGE_BASH_IMAGES_OUT",context_source_parameter:"IMAGE_BASH_CONTEXT_OUT"}});
    }
    if(row.parameter==="HMB_IMAGE_GENERATION_UI"){
      add("native-generate","hmb-image-generate|billing-refresh",{busy:false},{nativeGenerate:true});
      add("billing-gallery","hmb-image-generate|billing-refresh",{busy:false},{nativeGenerate:true,billing:true});
    }
    if(row.parameter==="HMB_ANALYSIS_UI_STATE"){
      add("during-analysis","action=cancel|action=analyze",{busy:true,running:true});
      add("audio","toggle-range|remove-interval|action=analyze",{slot:{kind:"audio",origin:"prompt",source_id:"audio:example",categories:[]},
        source:{kind:"audio",source_id:"audio:example",name:"fixture.wav",duration_seconds:2}});
    }
    if(row.parameter==="HMB_SOUND_UI_STATE"){
      add("many-sounds","more|action=site-settings|pf-site|pf-remove|pf-close|pf-done",{catalog_folder:"",
        assets:Array.from({length:94},(_,i)=>({source_uid:"source-"+i,name:"Voice "+i,relative_path:"Dialogue/"+i+".wav",role:"Dialogue",extension:".wav"})),
        site_settings:{selected_site_id:"copy",write_site_id:"hq",generation:1,revision:"1".repeat(64),links:[{id:"copy",root:"C:/synthetic/second",name:"Secondary"}]}});
    }
    if(row.parameter==="HMB_AGENT_UI"){
      add("rebind-selection","agent-rebind-confirm",{...linked,manual_rebind:{required:true,status:"required",source_node_name:"Fixture",expected_source_digest:"b".repeat(64)}},{selectRebind:true});
    }
    if(row.parameter==="HMB_SEEDANCE_SHOT_UI"){
      add("model-confirmation","model-reset-",{
        model_change_confirmation:{token:"test-2-6-switch",from_model:"Seedance 2.5",to_model:"Seedance 2.6"}});
      add("manager","generator-(select|run|reset|indicator)|reset-(yes|no)|gallery-jump",{
        shot_manager:{revision:1,expanded:true,last_shot_uuid:shot.shot_uuid,request_id:"",
          rows:shots.map(item=>({...item,status:"ready",running:false,locked:false,detail:"준비 완료"}))},
        generation:{schema:"hmb-seedance-generation-preview",version:1,phase:"idle",job_id:"",media_revision:0},
        draft:{visible:false,final_available:false,job_id:"",busy:false}},{stack:true});
      extra.push({name:"legacy-draft",match:"hmb-seedance-final",value:{schema:"hmb-seedance-shot-ui",schema_version:2,
        shot_catalog:catalog,shot,generation:{schema:"hmb-seedance-generation-preview",version:1,phase:"succeeded",job_id:"draft-1",media_revision:1},
        draft:{visible:true,action:"Draft (480p)",preview_available:false,final_available:true,job_id:"job-"+"1".repeat(32),effective_resolution:"1080p",busy:false,reason:""}}});
    }
    if(row.parameter==="HMB_PICKER_STATE"){
      const videos=shots.map((s,i)=>({video_uid:"clip-"+i,source_uid:"clip-"+i,video_path:"C:/fixture/source"+i+".mp4",
        picker_shot_uuid:s.shot_uuid,width:96,height:64,frame_count:48,duration_seconds:2}));
      const base={videos,preview_video_uid:"clip-0",selected_video_uid:"clip-0",
        picker_shots:shots.map((s,i)=>({...s,workspace_uuid:s.shot_uuid,bound_shot_uuid:s.shot_uuid,
          video_asset_uids:["clip-"+i],selected_video_uids:["clip-"+i],preview_video_uid:"clip-"+i,revision:1}))};
      for(const kind of ["crop","concatenate"]){
        add("tool-"+kind,"picker-tool-action|picker-tool-remove|picker-tool-preview|picker-tools-input|clear-crop",
          {...base,video_tools_by_shot:{[shot.shot_uuid]:{active_tool:kind,concatenate:{input_uids:["clip-0","clip-1"],
            inputs:[videos[0].video_path,videos[1].video_path]},crop:{input:videos[0].video_path,source_uid:"clip-0",width:64,height:48}}}},{expandPicker:true});
      }
      add("tool-result","picker-tool-action=(result|add_result)",{...base,video_tools_status:{picker_shot_uuid:shot.shot_uuid,
        status:"completed",progress:1,output:{output_path:"C:/fixture/output.mp4",metadata:{width:96,height:64,frame_count:48}}},
        video_tools_output:"C:/fixture/output.mp4"},{expandPicker:true});
      add("tool-cancel","picker-tool-action=cancel",{...base,video_tools_status:{picker_shot_uuid:shot.shot_uuid,status:"running",progress:.4}},{expandPicker:true});
    }
    return extra;
  }
  if(task==="24")return [{...list[Math.min(1,list.length-1)],name:"disabled",disabled:true}];
  return list;
}
