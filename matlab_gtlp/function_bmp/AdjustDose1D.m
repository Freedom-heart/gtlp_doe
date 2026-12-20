function [dose3] = AdjustDose1D(phi,DoeParm,amp0_max,offset)
% x: dose profile
% DoeParm: parameters struct
% depth_max: maxmum depth corresponding to x=255
% amp0_max: maximum LP factor
% offset: apply offset to initial mean dose
if nargin<4
    offset = 0;
end
if nargin<3
    amp0_max = 3;
end

%% load files
% load gt file
addpath([DoeParm.calPath,'function'])
load([DoeParm.calPath,DoeParm.gtFile]);
[gt_fun,~] = gt_load(gt_model);
% load lp file
load([DoeParm.calPath,DoeParm.lpFile]);
f_max = lp_model.f_max;
lp_fun = @(x) lp_model.lp_fit(x)';
%% normalize
phi2z = @(x) x/2/pi*(DoeParm.lambda/(DoeParm.n-1));
z_target = phi2z(phi(:)');
dep_target = max(z_target) - z_target + min(z_target);
%% apply offset & scaling
dep0 = (max(dep_target)-min(dep_target))/2; % mean dose
dep0_new = gt_model.dep_max/2 + offset; % centralize mean dose
dep_target = (dep_target-dep0) + dep0_new;
dep_target(dep_target<0) = 0; 
dep_target(dep_target>gt_model.dep_max) = gt_model.dep_max;

%% apply graytable
dose2 = gt_fun(dep_target)';
dose2(dose2<0) = 0; dose2(dose2>255) = 255;

%% apply lp
N = length(dose2);
Dose2 = fftshift(fft(dose2))/N;
df = 1/N/DoeParm.pixelSize;
f0 = (-floor(N/2):ceil(N/2)-1)*df;
amp0 = lp_fun(abs(f0))';
% amp0(abs(f0)>f_max) = 1;
amp0(amp0>amp0_max)=amp0_max;
amp0(abs(f0)<df/2) = 1;
dose3 = ifft(ifftshift(Dose2.*amp0))*N;

% normalize
dose3 = dose3(:)';
dose3(dose3<0) = 0;
dose3(dose3>255) = 255;

end