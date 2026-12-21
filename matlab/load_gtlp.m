function [gt_model, lp_model] = load_gtlp(gt_file, lp_file)
% Restore callable curves from GTLP Studio's compact numeric MAT files.
% [gt_model, lp_model] = load_gtlp('GT.mat','LP.mat');
% gt_model.gt_fit(depth_um), gt_model.dose_fit(gray), lp_model.mtf_fit(f)
s = load(gt_file);
g = s.gt_model;
forward = curve(g.dose_type, g.dose_coeff);
if strcmp(g.gt_type,'inverse')
    x = linspace(g.dose_x(1),g.dose_x(2),65537);
    if strcmp(g.dose_type,'linear')
        x = reshape(g.dose_coeff(1:end/2),1,[]);
    elseif strcmp(g.dose_type,'pchip')
        x = unique([x, reshape(g.dose_coeff(1:end/2),1,[])]);
    end
    [y,idx] = unique(forward(x),'last');
    inverse = @(v) interp1(y,x(idx),bound(v,[y(1),y(end)]),'linear');
else
    inverse = curve(g.gt_type, g.gt_coeff);
end
g.dose_fit = @(x) max(0, forward(bound(x, g.dose_x)));
g.gt_fit = @(x) bound(inverse(bound(x, g.gt_x)), g.dose_x);
g.dose_y = g.dose_fit(g.dose_x);
g.gt_y = g.gt_fit(g.gt_x);
gt_model = g;
lp_model = [];
if nargin < 2, return; end
p = load(lp_file);
if isfield(s, 'pattern_id') && isfield(p,'pattern_id') && ~strcmp(s.pattern_id,p.pattern_id)
    error('Different GT and LP chart configurations.');
end
m = p.lp_model;
fn = curve(m.fit_type, m.mtf_coeff);
if ~ismember(m.fit_type, {'gaussian','lorentz','lorentz2','linear','pchip'})
    f0 = m.f_min;
    fn = @(x) fn(max(f0,x)) + (1-fn(f0)).*max(0,1-x./f0);
end
m.mtf_fit = @(x) min(1,fn(bound(x,[0,m.f_max])));
lp_model = m;
end

function y = bound(x, limits)
y = min(limits(2),max(limits(1),double(x)));
end

function fn = curve(kind,c)
c = double(c(:).');
switch kind
    case {'linear','pchip'}
        n = numel(c)/2;
        fn = @(x) interp1(c(1:n),c(n+1:end),x,kind);
    case {'poly2','poly3','poly4','poly5','poly6','poly7','poly8','bernstein5'}
        fn = @(x) polyval(c,x);
    case 'exp1'
        fn = @(x) c(1).*exp(c(2).*x);
    case 'exp2'
        fn = @(x) c(1).*exp(c(2).*x)+c(3).*exp(c(4).*x);
    case 'power1'
        fn = @(x) c(1).*x.^c(2);
    case 'power2'
        fn = @(x) c(1).*x.^c(2)+c(3);
    case 'gaussian'
        fn = @(x) exp(-c(1).*x.^2);
    case 'lorentz'
        fn = @(x) 1./(1+c(1).*x.^2);
    case 'lorentz2'
        fn = @(x) (1+c(1).*x.^2).^(-c(2));
    otherwise
        error('Unknown model %s',kind);
end
end
