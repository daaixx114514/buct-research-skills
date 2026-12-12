"""Explicitly selected analyses. No implicit hypothesis testing or feature selection."""
import numpy as np
import json
from audit import plain

def analyze(d,job,r):
    from scipy import stats
    kind=job["kind"];cols=job["fields"]
    if not cols or len(set(cols))!=len(cols):raise ValueError("specify distinct variables")
    name=job["name"]
    roles=[job[k] for k in ("group","target","cluster") if job.get(k)]
    if set(roles)&set(cols):raise ValueError("exclude labels and clustering IDs from predictors")
    use=d.dropna(subset=cols+roles).copy()
    if len(use)<3:raise ValueError("fewer than three complete observations")
    raw=use[cols].to_numpy(dtype=float)
    if not np.isfinite(raw).all():raise ValueError("nonfinite input")
    data=dict(method=kind,fields=cols,n=len(use),excluded=d.loc[~d._rid.isin(use._rid),"_rid"].tolist(),included=use._rid.tolist())
    if kind in ("ols","regression_cv"):
        target=use[job["target"]].to_numpy(float)
        if not np.isfinite(target).all() or not np.ptp(target):
            raise ValueError("constant or nonfinite target: R-squared undefined")
    if kind in ("pearson","spearman"):
        if len(cols)!=2 or any(np.ptp(x)==0 for x in raw.T):raise ValueError("need two varying fields")
        a,b=raw.T
        if kind=="pearson":
            test=stats.pearsonr(a,b);rho,p=test
            if len(a)>3 and hasattr(test,"confidence_interval"):
                data["fisher_ci95"]=list(test.confidence_interval())
        else:rho,p=stats.spearmanr(a,b)
        data.update(coefficient=rho,p=p,alternative="two-sided",df=len(use)-2 if kind=="pearson" else None)
    elif kind in ("welch","anova","welch_anova","kruskal"):
        import infer
        if len(cols)!=1:raise ValueError("choose one response per comparison")
        g=job["group"];y=cols[0]
        labels=job.get("levels",list(use[g].unique()))
        if len(set(labels))!=len(labels) or len(labels)<2:raise ValueError("specify distinct levels")
        samples=[use.loc[use[g]==k,y].to_numpy(float) for k in labels]
        if min(map(len,samples))<2:raise ValueError("each level needs at least two observations")
        keep=use[g].isin(labels)
        data.update(included=use.loc[keep,"_rid"].tolist(),n=int(keep.sum()),
                    excluded=d.loc[~d._rid.isin(use.loc[keep,"_rid"]),"_rid"].tolist(),
                    levels=labels,group_sizes=list(map(len,samples)))
        if any(np.ptp(x)>0 for x in samples):
            lev=stats.levene(*samples,center="median")
            if np.isfinite(lev.pvalue):data["brown_forsythe_p"]=lev.pvalue
        data["shapiro_p"]=[stats.shapiro(x).pvalue if 3<=len(x)<=5000 and np.ptp(x)>0 else None for x in samples]
        if kind=="welch":
            if "levels" not in job or len(labels)!=2:raise ValueError("ordered pair of levels required")
            data["test"]=infer.contrast(*samples)
        elif kind=="anova":data["test"]=infer.one_way(samples)
        elif kind=="welch_anova":
            from statsmodels.stats.oneway import anova_oneway
            t=anova_oneway(samples,use_var="unequal")
            if not np.isfinite(t.pvalue):raise ValueError("undefined Welch ANOVA")
            data["test"]=dict(F=t.statistic,df=list(t.df),p=t.pvalue)
        else:
            h,p=stats.kruskal(*samples)
            data["test"]=dict(H=h,df=len(samples)-1,p=p,epsilon_squared=max(0,(h-len(samples)+1)/(sum(map(len,samples))-len(samples))))
    elif kind=="ols":
        import statsmodels.api as sm
        x=sm.add_constant(use[cols].astype(float),has_constant="add")
        if len(use)<=x.shape[1] or np.linalg.matrix_rank(x)<x.shape[1]:raise ValueError("underdetermined or rank deficient design")
        model=sm.OLS(use[job["target"]].astype(float),x).fit(cov_type=job.get("covariance","HC3"))
        data.update(target=job["target"],r2=model.rsquared,adj_r2=model.rsquared_adj,df_resid=model.df_resid,
                    covariance=model.cov_type,condition_number=model.condition_number,
                    parameters=[dict(term=k,estimate=model.params[k],se=model.bse[k],p=model.pvalues[k],
                                     ci95=list(model.conf_int().loc[k])) for k in x.columns])
        r.table(name+".residuals.csv",use[["_rid"]].assign(fitted=model.fittedvalues,residual=model.resid))
    elif kind=="pca":
        from sklearn.preprocessing import StandardScaler
        from sklearn.decomposition import PCA
        if not np.all(np.ptp(raw,axis=0)>0):raise ValueError("drop and document constant predictors")
        x=StandardScaler().fit_transform(raw)
        p=PCA(n_components=job.get("components",min(x.shape)),svd_solver="full")
        z=p.fit_transform(x)
        data.update(scaling="z-score, population SD",variance_ratio=p.explained_variance_ratio_,
                    axes=p.components_,eigenvalues=p.explained_variance_,loadings=p.components_.T*np.sqrt(p.explained_variance_))
        r.table(name+".scores.csv",use[["_rid"]].assign(**{"PC"+str(i+1):v for i,v in enumerate(z.T)}))
    elif kind in ("regression_cv","classification_cv"):
        from sklearn.model_selection import GroupKFold,StratifiedKFold,KFold
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.linear_model import Ridge,LogisticRegression
        from sklearn.dummy import DummyClassifier,DummyRegressor
        from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score,f1_score,accuracy_score,confusion_matrix
        from sklearn.base import clone
        classification=kind=="classification_cv";y=use[job["target"]].to_numpy()
        k=job.get("folds",5);seed=job.get("seed",721)
        candidate=make_pipeline(StandardScaler(),LogisticRegression(max_iter=3000,random_state=seed) if classification else Ridge(alpha=1.0))
        control=DummyClassifier(strategy="most_frequent") if classification else DummyRegressor(strategy="mean")
        cluster=job.get("cluster")
        if cluster:
            cv=GroupKFold(n_splits=k).split(raw,y,groups=use[cluster].to_numpy())
        else:
            if classification and min(np.unique(y,return_counts=True)[1])<k:raise ValueError("too few per class")
            cv=(StratifiedKFold if classification else KFold)(n_splits=k,shuffle=True,random_state=seed).split(raw,y)
        pred=np.empty_like(y,dtype=y.dtype if classification else float);base=np.empty_like(pred);fold=np.zeros(len(y),int)
        for i,(train,test) in enumerate(cv,1):
            if classification and set(y[train])!=set(y):raise ValueError("training fold missing a class")
            for est,z in ((candidate,pred),(control,base)):z[test]=clone(est).fit(raw[train],y[train]).predict(raw[test])
            fold[test]=i
        if not fold.all():raise ValueError("incomplete predictions")
        def metrics(z):
            if classification:return dict(accuracy=accuracy_score(y,z),macro_f1=f1_score(y,z,average="macro"),labels=np.unique(y),confusion_matrix=confusion_matrix(y,z))
            return dict(mae=mean_absolute_error(y,z),rmse=np.sqrt(mean_squared_error(y,z)),r2=r2_score(y,z))
        data.update(model=str(candidate),baseline=str(control),target=job["target"],seed=seed,folds=k,cluster=cluster,
                    out_of_fold=metrics(pred),control=metrics(base))
        r.table(name+".predictions.csv",use[["_rid"]].assign(fold=fold,observed=y,prediction=pred,baseline=base))
    else:raise ValueError("unknown analysis "+kind)
    result=plain(data)
    json.dumps(result,allow_nan=False)
    return result
