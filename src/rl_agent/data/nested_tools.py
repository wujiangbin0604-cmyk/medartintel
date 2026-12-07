"""Runtime tools for V2 final or specific held-out cross-fit bundle."""
import time
import joblib
import numpy as np
import torch
from ..common import read,sha256
from .tools import signal_features
from ..analysis.calibration import apply_temperature
from research_extensions.rhythm_fusion.src.data import transform
from research_extensions.rhythm_fusion.src.models import make_model,forward


class NestedTools:
    def __init__(self,fold_root,bundle='final'):
        started=time.perf_counter();self.root=fold_root;folder=fold_root/'base'/bundle
        completed=read(folder/'completed.json')
        for name,value in completed['hashes'].items():
            if name.endswith(('.pt','.joblib','.json')) and sha256(folder/name)!=value:raise ValueError('Nested model hash mismatch')
        self.scaler=read(folder/'scaler.json');self.neural={}
        for action,name in ((0,'A0'),(4,'A2')):
            b=torch.load(folder/f'{name}.pt',map_location='cpu',weights_only=True)
            net=make_model(name,len(b['classes']));net.load_state_dict(b['state_dict']);net.eval()
            self.neural[action]=(net,name);self.classes=b['classes']
        self.rf=joblib.load(folder/'rf.joblib');self.lr=joblib.load(folder/'lr.joblib')
        self.temperatures=read(fold_root/'cache/calibration.json')['tools']
        self.load_ms=1000*(time.perf_counter()-started)

    def execute(self,wave,rr,mask,action):
        started=time.perf_counter();wave=np.asarray(wave,np.float32).reshape(1,1,253)
        if action in (0,4):
            x,r=transform(wave,np.asarray(rr)[None],np.asarray(mask)[None],self.scaler)
            prepared=time.perf_counter();net,name=self.neural[action]
            with torch.inference_mode():p=forward(net,name,torch.from_numpy(x),torch.from_numpy(r)).softmax(1).numpy()[0]
        elif action in (1,2):
            x=((wave.reshape(1,-1)-self.scaler['wave_mean'])/self.scaler['wave_std']).astype(np.float32)
            prepared=time.perf_counter();p=(self.rf if action==1 else self.lr).predict_proba(x)[0]
        elif action==3:
            prepared=time.perf_counter();p=np.where(mask,rr,np.nan).astype(np.float32)
        else:
            prepared=time.perf_counter();m,q=signal_features(wave);p=q if action==5 else m
        if action in (0,1,2,4):
            p=apply_temperature(p,self.temperatures[str(action)]['temperature'])
            p=np.pad(p,(0,4-len(self.classes))).astype(np.float32)
        self.last_timing={'preprocessing_ms':1000*(prepared-started),'forward_or_feature_ms':1000*(time.perf_counter()-prepared),
                          'total_ms':1000*(time.perf_counter()-started),'model_load_ms_once':self.load_ms}
        return p
