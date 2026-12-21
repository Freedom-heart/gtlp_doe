function [gt_model, lp_model] = load_gtlp(gt_file, lp_file)
% Analytic curves, with input saturation only outside the calibration range.
s = load(gt_file);
g = s.gt_model;
forward = curve(g.dose_type, g.dose_coeff);
if strcmp(g.gt_type,'inverse')
    c = g.dose_coeff;
    switch g.dose_type
        case 'logsoftplus'
            inverse = @(y) c(3) + log(expm1(expm1((y-c(4))./c(1))./c(5)))./c(2);
        case 'softplus'
            inverse = @(y) c(3) + log(expm1((y-c(4))./c(1)))./c(2);
        case 'poly1'
            inverse = @(y) (y-c(2))./c(1);
        otherwise
            inverse = @(y) solve_poly(c,g.dose_x,y);
    end
else
    inverse = curve(g.gt_type, g.gt_coeff);
end
g.dose_fit = @(x) forward(bound(x, g.dose_x));
g.gt_fit = @(x) bound(inverse(bound(x, g.gt_x)), g.dose_x);
g.dose_y = g.dose_fit(g.dose_x);
g.gt_y = g.gt_fit(g.gt_x);
gt_model = g;
lp_model = [];
if nargin < 2, return; end
p = load(lp_file);
if isfield(s,'pattern_id') && isfield(p,'pattern_id') && ~strcmp(s.pattern_id,p.pattern_id)
    error('Different GT and LP chart configurations.');
end
m = p.lp_model;
if isfield(m,'f_min') && ~isfield(m,'analytic') && ~ismember(m.fit_type,{'gaussian','lorentz','lorentz2'})
    error('Legacy segmented LP. Recalibrate from CSV.');
end
fn = curve(m.fit_type, m.mtf_coeff);
m.mtf_fit = @(x) fn(bound(x,[0,m.f_max]));
lp_model = m;
end

function x = solve_poly(c,limits,y)
% Solve the single strictly increasing polynomial without a lookup table.
lo = zeros(size(y)) + limits(1);
hi = zeros(size(y)) + limits(2);
for i = 1:48
    x = (lo+hi)/2;
    below = polyval(c,x)<y;
    lo(below) = x(below);
    hi(~below) = x(~below);
end
x = (lo+hi)/2;
end

function y = bound(x, limits)
y = min(limits(2),max(limits(1),double(x)));
end

function fn = curve(kind,c)
c = double(c(:).');
switch kind
    case 'logsoftplus'
        fn = @(x) c(1).*log1p(c(5).*log1p(exp(c(2).*(x-c(3)))))+c(4);
    case 'softplus'
        fn = @(x) c(1).*log1p(exp(c(2).*(x-c(3))))+c(4);
    case {'poly1','poly2','poly3','poly4','poly5','poly6','poly7','poly8','bernstein5'}
        fn = @(x) polyval(c,x);
    case 'exp1'
        fn = @(x) c(1).*exp(c(2).*x);
    case 'exp2'
        fn = @(x) c(1).*exp(c(2).*x)+c(3).*exp(c(4).*x);
    case 'gaussian'
        fn = @(x) exp(-c(1).*x.^2);
    case 'lorentz'
        fn = @(x) 1./(1+c(1).*x.^2);
    case 'lorentz2'
        fn = @(x) (1+c(1).*x.^2).^(-c(2));
    otherwise
        error('Unsupported or removed model %s. Recalibrate from CSV.',kind);
end
end
